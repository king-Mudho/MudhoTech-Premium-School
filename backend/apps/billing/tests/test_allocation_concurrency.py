"""Concurrent cashiers must not spend the same receipt twice."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

import pytest
from django.db import close_old_connections, connections
from django.core.management import call_command

from apps.billing.models import FeeStructure, FeeStructureLine, Payment, PaymentAllocation
from apps.billing.services import invoicing_service, payment_service
from apps.billing.services.invoicing_service import BillingError


@pytest.mark.django_db(transaction=True)
def test_one_receipt_cannot_be_allocated_to_two_invoices_at_once(
    enrolment, structure, term2, tuition, seeded
):
    # Transactional tests flush the database after completion; restore shared
    # sequences even when another transactional test ran first.
    call_command("seed_foundation", verbosity=0)
    first = invoicing_service.raise_invoice(enrolment=enrolment, structure=structure)
    second_structure = FeeStructure.objects.create(
        academic_year=enrolment.academic_year, term=term2, name="Second term"
    )
    FeeStructureLine.objects.create(
        structure=second_structure, fee_type=tuition, amount=Decimal("300")
    )
    second = invoicing_service.raise_invoice(enrolment=enrolment, structure=second_structure)
    payment = payment_service.receive_payment(learner=enrolment.learner, amount=Decimal("100"))
    barrier = Barrier(2)

    def allocate(invoice_id):
        close_old_connections()
        try:
            receipt = Payment.objects.get(pk=payment.pk)
            barrier.wait(timeout=10)
            try:
                payment_service.allocate(payment=receipt, invoice_id=invoice_id, amount=Decimal("80"))
                return "allocated"
            except BillingError as exc:
                return exc.code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(allocate, [first.pk, second.pk]))
    assert sorted(outcomes) == ["allocated", "exceeds_payment"]
    payment.refresh_from_db()
    assert payment.allocated == Decimal("80")
    assert payment.unallocated == Decimal("20")


@pytest.mark.django_db(transaction=True)
def test_simultaneous_allocation_creates_do_not_merge_duplicates(enrolment, structure):
    call_command("seed_foundation", verbosity=0)
    invoice = invoicing_service.raise_invoice(enrolment=enrolment, structure=structure)
    payment = payment_service.receive_payment(learner=enrolment.learner, amount=Decimal("100"))
    barrier = Barrier(2, timeout=10)

    def create_one():
        close_old_connections()
        try:
            barrier.wait()
            try:
                payment_service.allocate(payment=payment, invoice_id=invoice.pk, amount=Decimal("20"), merge_existing=False)
                return "created"
            except BillingError as exc:
                return exc.code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: create_one(), range(2)))
    assert sorted(outcomes) == ["allocation_exists", "created"]
    assert payment.allocations.count() == 1
    assert payment.allocated == Decimal("20")
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("20")


@pytest.mark.django_db(transaction=True)
def test_simultaneous_allocation_reversals_do_not_both_succeed(enrolment, structure):
    call_command("seed_foundation", verbosity=0)
    invoice = invoicing_service.raise_invoice(enrolment=enrolment, structure=structure)
    payment = payment_service.receive_payment(learner=enrolment.learner, amount=Decimal("100"),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("20")}])
    allocation_id = payment.allocations.get().pk
    barrier = Barrier(2, timeout=10)

    def reverse_one(_):
        close_old_connections()
        try:
            allocation = PaymentAllocation.objects.get(pk=allocation_id)
            barrier.wait()
            try:
                payment_service.reverse_allocation(allocation=allocation)
                return "reversed"
            except BillingError as exc:
                return exc.code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(reverse_one, range(2)))
    assert sorted(outcomes) == ["allocation_changed", "reversed"]
    assert not PaymentAllocation.objects.filter(pk=allocation_id).exists()
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("0")


@pytest.mark.django_db(transaction=True)
def test_cancelling_and_allocating_at_once_never_leaves_money_on_a_cancelled_invoice(enrolment, structure):
    call_command("seed_foundation", verbosity=0)
    invoice = invoicing_service.raise_invoice(enrolment=enrolment, structure=structure)
    payment = payment_service.receive_payment(learner=enrolment.learner, amount=Decimal("100"))
    barrier = Barrier(2, timeout=10)

    def run(action):
        close_old_connections()
        try:
            barrier.wait()
            try:
                if action == "cancel":
                    from apps.billing.models import Invoice

                    invoicing_service.cancel_invoice(invoice=Invoice.objects.get(pk=invoice.pk))
                    return "cancelled"
                payment_service.allocate(payment=payment, invoice_id=invoice.pk, amount=Decimal("40"))
                return "allocated"
            except BillingError as exc:
                return exc.code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(run, ["cancel", "allocate"]))
    invoice.refresh_from_db()
    assert sorted(outcomes) in (["allocated", "invoice_has_payments"], ["cancelled", "invoice_cancelled"])
    assert not (invoice.status == "cancelled" and invoice.amount_paid > 0)
