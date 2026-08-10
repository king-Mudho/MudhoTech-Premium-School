"""
Receiving money and allocating it to invoices.

This replaces `Studentfee::addstudentfee()` — the method Phase 1 found to contain
a hardcoded `$id = 126`, an unreachable branch, two undefined variables, a
receipt number derived from `COUNT(*)`, and no permission check on the write.

BR-BIL-001  A payment is a row.
BR-BIL-002  Receipt numbers come from a sequence, not a row count.
BR-BIL-005  The collector is recorded.
BR-BIL-012  An allocation cannot exceed the payment's unallocated amount.
BR-BIL-013  An allocation cannot exceed the invoice's outstanding balance.
BR-BIL-020  Every payment write is atomic.
BR-BIL-021  Money is never allocated to a cancelled invoice.
"""

from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.billing.models import Invoice, InvoiceStatus, Payment, PaymentAllocation
from apps.billing.services.invoicing_service import BillingError, recalculate_invoice
from apps.core.fields import ZERO
from apps.schoolsettings.services import numbering_service


def _quantise(value):
    return Decimal(value).quantize(Decimal("0.0001"))


@transaction.atomic
def receive_payment(
    *,
    learner,
    amount,
    method="cash",
    received_on=None,
    reference="",
    note="",
    allocations=None,
    received_by=None,
    user=None,
):
    """
    Record money received, optionally allocating it across invoices in one call.

    `allocations` is [{invoice: <id>, amount: <decimal>}, ...]. Omit it to take
    the money as an unallocated credit on the learner's account — something
    legacy could not represent at all, because a payment only existed *inside* a
    fee's JSON blob and therefore had to belong to exactly one fee.
    """
    amount = _quantise(amount)
    if amount <= ZERO:
        raise BillingError("amount_not_positive", "A payment must be greater than zero.")

    payment = Payment.objects.create(
        number=numbering_service.allocate("fee_receipt"),
        learner=learner,
        amount=amount,
        method=method,
        received_on=received_on or timezone.localdate(),
        reference=reference,
        note=note,
        received_by=received_by or user,
        created_by=user,
        updated_by=user,
    )

    for entry in allocations or []:
        allocate(
            payment=payment,
            invoice_id=entry["invoice"],
            amount=entry["amount"],
            user=user,
        )

    return payment


@transaction.atomic
def allocate(*, payment, invoice_id, amount, user=None):
    """Apply part of a payment to one invoice, bounded on both sides."""
    amount = _quantise(amount)
    if amount <= ZERO:
        raise BillingError("amount_not_positive", "An allocation must be greater than zero.")

    # Lock the invoice so two concurrent allocations cannot both see the same
    # balance. Legacy's read-modify-write on a TEXT column had no lock at all,
    # which is how two simultaneous payments silently overwrote each other.
    invoice = (
        Invoice.objects.select_for_update()
        .filter(pk=invoice_id)
        .select_related("enrolment__learner")
        .first()
    )
    if invoice is None:
        raise BillingError("invoice_not_found", "That invoice does not exist.")

    # BR-BIL-021
    if invoice.status == InvoiceStatus.CANCELLED:
        raise BillingError(
            "invoice_cancelled", "Money cannot be allocated to a cancelled invoice."
        )

    if invoice.enrolment.learner_id != payment.learner_id:
        raise BillingError(
            "learner_mismatch",
            "That invoice belongs to a different learner.",
        )

    # BR-BIL-012
    if amount > payment.unallocated:
        raise BillingError(
            "exceeds_payment",
            f"Only {payment.unallocated} of this receipt is unallocated.",
        )

    # BR-BIL-013
    balance = invoice.total - invoice.amount_paid
    if amount > balance:
        raise BillingError(
            "exceeds_invoice_balance",
            f"Invoice {invoice.number} only has {balance} outstanding.",
        )

    existing = PaymentAllocation.objects.filter(
        payment=payment, invoice=invoice
    ).first()
    if existing:
        existing.amount = _quantise(existing.amount + amount)
        existing.updated_by = user
        existing.save(update_fields=["amount", "updated_by", "updated_at"])
        allocation = existing
    else:
        allocation = PaymentAllocation.objects.create(
            payment=payment,
            invoice=invoice,
            amount=amount,
            created_by=user,
            updated_by=user,
        )

    recalculate_invoice(invoice)
    return allocation


@transaction.atomic
def auto_allocate(*, payment, user=None):
    """
    Spread a payment across the learner's outstanding invoices, oldest first.

    A convenience the legacy system had no way to offer — allocation did not
    exist as a concept, so a cashier had to pick one fee and pay into it.
    """
    remaining = payment.unallocated
    if remaining <= ZERO:
        return {"allocated": ZERO, "invoices": []}

    invoices = (
        Invoice.objects.select_for_update()
        .filter(enrolment__learner=payment.learner)
        .exclude(status__in=[InvoiceStatus.CANCELLED, InvoiceStatus.PAID])
        .order_by("issued_on", "id")
    )

    touched = []
    for invoice in invoices:
        if remaining <= ZERO:
            break
        balance = invoice.total - invoice.amount_paid
        if balance <= ZERO:
            continue
        portion = min(balance, remaining)
        allocate(payment=payment, invoice_id=invoice.pk, amount=portion, user=user)
        remaining -= portion
        touched.append(invoice.pk)

    return {"allocated": payment.allocated, "invoices": touched}


@transaction.atomic
def reverse_allocation(*, allocation, user=None):
    """
    Undo an allocation, returning the money to the payment as unallocated credit.

    The allocation row is removed rather than negated, because it is a link, not
    a ledger entry — the Payment itself is the immutable financial record and is
    never deleted.
    """
    invoice = (
        Invoice.objects.select_for_update().filter(pk=allocation.invoice_id).first()
    )
    allocation.delete()
    if invoice:
        recalculate_invoice(invoice)
    return invoice


def receipt(payment):
    """Everything needed to print or render a receipt."""
    allocations = payment.allocations.select_related("invoice__term").all()
    return {
        "number": payment.number,
        "learner": payment.learner.full_name,
        "admission_no": payment.learner.admission_no,
        "received_on": payment.received_on,
        "amount": payment.amount,
        "method": payment.get_method_display(),
        "reference": payment.reference,
        "received_by": (
            payment.received_by.full_name if payment.received_by_id else None
        ),
        "allocations": [
            {
                "invoice": a.invoice.number,
                "term": a.invoice.term.name,
                "amount": a.amount,
            }
            for a in allocations
        ],
        "allocated": payment.allocated,
        "unallocated": payment.unallocated,
    }
