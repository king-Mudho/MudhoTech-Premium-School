"""
Billing rules — BR-BIL-001..021.

The highest-consequence module in the build. Every figure is asserted exactly,
to the cent, because these are the numbers a parent disputes.
"""

from decimal import Decimal

import pytest
from django.db.utils import IntegrityError

from apps.billing.models import (
    Invoice,
    InvoiceStatus,
    Payment,
    PaymentAllocation,
)
from apps.billing.services import invoicing_service, payment_service


# ---------------------------------------------------------------- invoicing


@pytest.mark.django_db
def test_invoice_is_raised_from_the_structure(invoice, structure):
    assert invoice.lines.count() == 2
    assert invoice.subtotal == Decimal("350.0000")
    assert invoice.total == Decimal("350.0000")
    assert invoice.status == InvoiceStatus.ISSUED


@pytest.mark.django_db
def test_invoice_is_term_scoped(invoice, term1):
    """BR-BIL-011 — per OQ-2, the school bills per term."""
    assert invoice.term == term1


@pytest.mark.django_db
def test_invoice_number_comes_from_a_sequence(invoice):
    assert invoice.number.startswith("INV")


@pytest.mark.django_db
def test_one_invoice_per_enrolment_per_term_per_structure(enrolment, structure, invoice):
    """BR-BIL-015."""
    with pytest.raises(invoicing_service.BillingError) as exc:
        invoicing_service.raise_invoice(enrolment=enrolment, structure=structure)
    assert exc.value.code == "invoice_exists"


@pytest.mark.django_db
def test_structure_for_another_class_level_is_refused(
    enrolment, year, term1, tuition, db
):
    from apps.academics.models import ClassLevel
    from apps.billing.models import FeeStructure, FeeStructureLine

    other_level = ClassLevel.objects.create(name="Grade 7", sequence=7)
    fs = FeeStructure.objects.create(
        academic_year=year, term=term1, class_level=other_level, name="Grade 7 Fees"
    )
    FeeStructureLine.objects.create(structure=fs, fee_type=tuition, amount=Decimal("400"))

    with pytest.raises(invoicing_service.BillingError) as exc:
        invoicing_service.raise_invoice(enrolment=enrolment, structure=fs)
    assert exc.value.code == "structure_not_for_class"


@pytest.mark.django_db
def test_empty_structure_cannot_be_invoiced(enrolment, year, term2):
    from apps.billing.models import FeeStructure

    empty = FeeStructure.objects.create(
        academic_year=year, term=term2, name="Empty"
    )
    with pytest.raises(invoicing_service.BillingError) as exc:
        invoicing_service.raise_invoice(enrolment=enrolment, structure=empty)
    assert exc.value.code == "structure_empty"


@pytest.mark.django_db
def test_bulk_invoicing_is_idempotent(structure, grade4, enrolments, seeded):
    first = invoicing_service.raise_invoices_for_class(
        structure=structure, class_section=grade4
    )
    second = invoicing_service.raise_invoices_for_class(
        structure=structure, class_section=grade4
    )
    assert first["raised"] == 3
    assert second["raised"] == 0
    assert second["skipped"] == 3
    assert Invoice.objects.count() == 3


# ---------------------------------------------------------------- discounts


@pytest.mark.django_db
def test_fixed_discount_reduces_the_total(invoice, fixed_discount):
    """
    BR-BIL-006. Legacy NEVER applied discounts — `addstudentfee()` passed an
    undefined `$student_fees_discount_id`, so the branch that marked a discount
    'applied' never ran.
    """
    invoicing_service.apply_discount(invoice=invoice, discount=fixed_discount)
    invoice.refresh_from_db()
    assert invoice.discount_total == Decimal("50.0000")
    assert invoice.total == Decimal("300.0000")


@pytest.mark.django_db
def test_percentage_discount_is_computed_from_the_subtotal(invoice, percent_discount):
    """10% of 350 is 35."""
    invoicing_service.apply_discount(invoice=invoice, discount=percent_discount)
    invoice.refresh_from_db()
    assert invoice.discount_total == Decimal("35.0000")
    assert invoice.total == Decimal("315.0000")


@pytest.mark.django_db
def test_discount_cannot_take_an_invoice_below_zero(invoice, year):
    """BR-BIL-017."""
    from apps.billing.models import Discount

    huge = Discount.objects.create(
        academic_year=year, name="Full waiver", kind="fixed", value=Decimal("999")
    )
    invoicing_service.apply_discount(invoice=invoice, discount=huge)
    invoice.refresh_from_db()
    assert invoice.discount_total == Decimal("350.0000")
    assert invoice.total == Decimal("0.0000")


@pytest.mark.django_db
def test_a_discount_cannot_be_applied_twice(invoice, fixed_discount):
    invoicing_service.apply_discount(invoice=invoice, discount=fixed_discount)
    with pytest.raises(invoicing_service.BillingError) as exc:
        invoicing_service.apply_discount(invoice=invoice, discount=fixed_discount)
    assert exc.value.code == "discount_already_applied"


# ----------------------------------------------------------------- payments


@pytest.mark.django_db
def test_payment_is_a_row_not_a_json_blob(learner, seeded):
    """
    BR-BIL-001 ★. Legacy stored payments as entries inside a JSON object in
    `student_fees_deposite.amount_detail` (TEXT), keyed by an incrementing
    inv_no — so no SUM(), no join, no constraint, and a read-modify-write race.
    """
    payment = payment_service.receive_payment(
        learner=learner, amount=Decimal("100")
    )
    assert isinstance(payment, Payment)
    assert payment.amount == Decimal("100.0000")
    # Aggregation is now possible in SQL, which it simply was not before.
    from django.db.models import Sum

    assert Payment.objects.aggregate(t=Sum("amount"))["t"] == Decimal("100.0000")


@pytest.mark.django_db
def test_receipt_number_comes_from_a_sequence(learner, seeded):
    """
    BR-BIL-002 ★. Legacy used `"REC" + sprintf('%04s', COUNT(*) + 1)` — a COUNT,
    not a MAX. Deleting any deposit made the next receipt collide.
    """
    first = payment_service.receive_payment(learner=learner, amount=Decimal("10"))
    second = payment_service.receive_payment(learner=learner, amount=Decimal("20"))
    assert first.number.startswith("REC")
    assert first.number != second.number


@pytest.mark.django_db
def test_deleting_a_payment_does_not_reuse_its_number(learner, seeded):
    """The exact failure legacy's COUNT(*) numbering produced."""
    first = payment_service.receive_payment(learner=learner, amount=Decimal("10"))
    second = payment_service.receive_payment(learner=learner, amount=Decimal("20"))
    first.delete()
    third = payment_service.receive_payment(learner=learner, amount=Decimal("30"))
    assert third.number not in {first.number, second.number}


@pytest.mark.django_db
def test_payment_records_the_collector(learner, seeded):
    """
    BR-BIL-005. Legacy appended an undefined `$collected_by` to the description,
    so the collector's identity was silently lost from every receipt.
    """
    from apps.accounts.models import User

    cashier = User.objects.create_user(username="till1", password="x")
    payment = payment_service.receive_payment(
        learner=learner, amount=Decimal("50"), user=cashier
    )
    assert payment.received_by == cashier


@pytest.mark.django_db
def test_zero_and_negative_payments_are_refused(learner, seeded):
    for bad in (Decimal("0"), Decimal("-5")):
        with pytest.raises(invoicing_service.BillingError) as exc:
            payment_service.receive_payment(learner=learner, amount=bad)
        assert exc.value.code == "amount_not_positive"


# --------------------------------------------------------------- allocation


@pytest.mark.django_db
def test_allocation_reduces_the_invoice_balance(invoice, learner, seeded):
    payment = payment_service.receive_payment(
        learner=learner,
        amount=Decimal("200"),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("200")}],
    )
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("200.0000")
    assert invoice.balance == Decimal("150.0000")
    assert invoice.status == InvoiceStatus.PART_PAID
    assert payment.unallocated == Decimal("0.0000")


@pytest.mark.django_db
def test_full_payment_marks_the_invoice_paid(invoice, learner, seeded):
    payment_service.receive_payment(
        learner=learner,
        amount=Decimal("350"),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("350")}],
    )
    invoice.refresh_from_db()
    assert invoice.balance == Decimal("0.0000")
    assert invoice.status == InvoiceStatus.PAID


@pytest.mark.django_db
def test_allocation_cannot_exceed_the_payment(invoice, learner, seeded):
    """BR-BIL-012."""
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("100"))
    with pytest.raises(invoicing_service.BillingError) as exc:
        payment_service.allocate(
            payment=payment, invoice_id=invoice.pk, amount=Decimal("150")
        )
    assert exc.value.code == "exceeds_payment"


@pytest.mark.django_db
def test_allocation_cannot_exceed_the_invoice_balance(invoice, learner, seeded):
    """BR-BIL-013 — you cannot overpay an invoice into a negative balance."""
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("500"))
    with pytest.raises(invoicing_service.BillingError) as exc:
        payment_service.allocate(
            payment=payment, invoice_id=invoice.pk, amount=Decimal("400")
        )
    assert exc.value.code == "exceeds_invoice_balance"


@pytest.mark.django_db
def test_money_cannot_be_allocated_to_another_learners_invoice(
    invoice, learners, seeded
):
    payment = payment_service.receive_payment(
        learner=learners[1], amount=Decimal("100")
    )
    with pytest.raises(invoicing_service.BillingError) as exc:
        payment_service.allocate(
            payment=payment, invoice_id=invoice.pk, amount=Decimal("100")
        )
    assert exc.value.code == "learner_mismatch"


@pytest.mark.django_db
def test_money_cannot_be_allocated_to_a_cancelled_invoice(invoice, learner, seeded):
    """BR-BIL-021."""
    invoicing_service.cancel_invoice(invoice=invoice)
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("100"))
    with pytest.raises(invoicing_service.BillingError) as exc:
        payment_service.allocate(
            payment=payment, invoice_id=invoice.pk, amount=Decimal("100")
        )
    assert exc.value.code == "invoice_cancelled"


@pytest.mark.django_db
def test_unallocated_money_is_a_credit_on_account(learner, seeded):
    """
    Legacy could not represent this at all — a payment only existed *inside* a
    fee's JSON blob, so it necessarily belonged to exactly one fee.
    """
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("500"))
    assert payment.unallocated == Decimal("500.0000")
    assert payment.allocated == Decimal("0.0000")


@pytest.mark.django_db
def test_auto_allocate_spreads_across_invoices_oldest_first(
    enrolment, structure, year, term2, tuition, learner, seeded
):
    from apps.billing.models import FeeStructure, FeeStructureLine

    first = invoicing_service.raise_invoice(enrolment=enrolment, structure=structure)

    second_structure = FeeStructure.objects.create(
        academic_year=year, term=term2, name="Term 2 Fees"
    )
    FeeStructureLine.objects.create(
        structure=second_structure, fee_type=tuition, amount=Decimal("300")
    )
    second = invoicing_service.raise_invoice(
        enrolment=enrolment, structure=second_structure
    )

    payment = payment_service.receive_payment(learner=learner, amount=Decimal("400"))
    payment_service.auto_allocate(payment=payment)

    first.refresh_from_db()
    second.refresh_from_db()
    assert first.balance == Decimal("0.0000")      # 350 cleared
    assert second.amount_paid == Decimal("50.0000")  # remaining 50
    assert payment.unallocated == Decimal("0.0000")


@pytest.mark.django_db
def test_reversing_an_allocation_returns_the_credit(invoice, learner, seeded):
    payment = payment_service.receive_payment(
        learner=learner,
        amount=Decimal("350"),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("350")}],
    )
    allocation = payment.allocations.get()
    payment_service.reverse_allocation(allocation=allocation)

    invoice.refresh_from_db()
    payment.refresh_from_db()
    assert invoice.amount_paid == Decimal("0.0000")
    assert invoice.status == InvoiceStatus.ISSUED
    assert payment.unallocated == Decimal("350.0000")


@pytest.mark.django_db
def test_allocation_is_unique_per_payment_and_invoice(invoice, learner, seeded):
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("300"))
    PaymentAllocation.objects.create(
        payment=payment, invoice=invoice, amount=Decimal("100")
    )
    with pytest.raises(IntegrityError):
        PaymentAllocation.objects.create(
            payment=payment, invoice=invoice, amount=Decimal("50")
        )


# ------------------------------------------------------------------ reports


@pytest.mark.django_db
def test_statement_shows_what_was_actually_paid(invoice, learner, seeded):
    """
    BR-BIL-004 ★. Legacy read `amount_detail['amount']` at the TOP level of the
    JSON blob, but payments were nested under inv_no keys — so isset() was always
    false, paid was always 0, and every learner appeared to owe the full fee no
    matter what they had paid.
    """
    payment_service.receive_payment(
        learner=learner,
        amount=Decimal("200"),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("200")}],
    )
    statement = invoicing_service.learner_statement(learner=learner)

    assert statement["total_billed"] == Decimal("350.0000")
    assert statement["total_paid"] == Decimal("200.0000")
    assert statement["balance"] == Decimal("150.0000")


@pytest.mark.django_db
def test_outstanding_report_excludes_settled_invoices(
    enrolments, structure, grade4, seeded
):
    invoicing_service.raise_invoices_for_class(
        structure=structure, class_section=grade4
    )
    settled = Invoice.objects.first()
    payment_service.receive_payment(
        learner=settled.enrolment.learner,
        amount=settled.total,
        allocations=[{"invoice": settled.pk, "amount": settled.total}],
    )

    rows = invoicing_service.outstanding_report(term=structure.term)
    numbers = {r["number"] for r in rows}
    assert settled.number not in numbers
    assert len(rows) == 2


@pytest.mark.django_db
def test_outstanding_report_is_ordered_by_largest_balance(
    enrolments, structure, grade4, seeded
):
    invoicing_service.raise_invoices_for_class(
        structure=structure, class_section=grade4
    )
    part_paid = Invoice.objects.first()
    payment_service.receive_payment(
        learner=part_paid.enrolment.learner,
        amount=Decimal("100"),
        allocations=[{"invoice": part_paid.pk, "amount": Decimal("100")}],
    )
    rows = invoicing_service.outstanding_report(term=structure.term)
    balances = [r["balance"] for r in rows]
    assert balances == sorted(balances, reverse=True)


@pytest.mark.django_db
def test_cancelled_invoice_cannot_be_cancelled_with_payments(invoice, learner, seeded):
    """BR-BIL-018."""
    payment_service.receive_payment(
        learner=learner,
        amount=Decimal("100"),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("100")}],
    )
    with pytest.raises(invoicing_service.BillingError) as exc:
        invoicing_service.cancel_invoice(invoice=invoice)
    assert exc.value.code == "invoice_has_payments"


@pytest.mark.django_db
def test_invoices_and_payments_are_soft_deleted(invoice, learner, seeded):
    """Financial history is never destroyed."""
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("10"))
    invoice_pk, payment_pk = invoice.pk, payment.pk

    invoice.delete()
    payment.delete()

    assert not Invoice.objects.filter(pk=invoice_pk).exists()
    assert Invoice.all_objects.filter(pk=invoice_pk).exists()
    assert not Payment.objects.filter(pk=payment_pk).exists()
    assert Payment.all_objects.filter(pk=payment_pk).exists()


@pytest.mark.django_db
def test_all_money_is_decimal(invoice, learner, seeded):
    """
    BR-BIL-009. Legacy `student_fees_master.amount` was float(10,2) while the
    structure line it derived from was decimal(10,2) — inconsistent within one chain.
    """
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("12.3456"))
    for value in (invoice.subtotal, invoice.total, payment.amount):
        assert isinstance(value, Decimal)
    assert payment.amount == Decimal("12.3456")


@pytest.mark.django_db
def test_a_discount_cannot_take_an_invoice_below_what_has_been_paid(invoice, learner, fixed_discount, seeded):
    """
    BR-BIL-022. 320 of 350 is paid; a 50 discount would make the invoice 300,
    leaving 20 of the receipt allocated to nothing. The allocation must be
    reduced first, so the money becomes credit on the learner's account.
    """
    payment_service.receive_payment(
        learner=learner,
        amount=Decimal("320"),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("320")}],
    )
    with pytest.raises(invoicing_service.BillingError) as exc:
        invoicing_service.apply_discount(invoice=invoice, discount=fixed_discount)
    assert exc.value.code == "discount_exceeds_balance"
    invoice.refresh_from_db()
    assert invoice.total == Decimal("350.0000")
    assert not invoice.discounts.exists()


@pytest.mark.django_db
def test_a_discount_may_use_up_exactly_the_outstanding_balance(invoice, learner, fixed_discount, seeded):
    payment_service.receive_payment(
        learner=learner,
        amount=Decimal("300"),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("300")}],
    )
    invoicing_service.apply_discount(invoice=invoice, discount=fixed_discount)
    invoice.refresh_from_db()
    assert invoice.total == Decimal("300.0000")
    assert invoice.status == "paid"


@pytest.mark.django_db
def test_a_discount_uses_the_invoice_as_saved_not_a_stale_copy(invoice, percent_discount, tuition, seeded):
    """A charge added since the caller loaded the invoice is included in a percent discount."""
    from apps.billing.models import Invoice

    stale = Invoice.objects.get(pk=invoice.pk)
    invoicing_service.add_charge(invoice=invoice, fee_type=tuition, amount=Decimal("150"), description="Trip")
    invoicing_service.apply_discount(invoice=stale, discount=percent_discount)
    invoice.refresh_from_db()
    assert invoice.discount_total == Decimal("50.0000")  # 10% of 500, not of 350
    assert invoice.total == Decimal("450.0000")
