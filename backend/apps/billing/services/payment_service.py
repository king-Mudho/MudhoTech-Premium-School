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

from apps.billing.models import Invoice, InvoiceStatus, Payment, PaymentAllocation, PaymentAllocationEvent
from apps.billing.services.invoicing_service import BillingError, recalculate_invoice
from apps.core.fields import ZERO
from apps.currency.services import currency_service
from apps.schoolsettings.services import numbering_service


def _post_to_ledger_payment(*, payment, user=None):
    """Dr Cash/Bank, Cr Accounts Receivable — see invoicing_service._post_to_ledger."""
    from apps.finance.services import billing_posting_service

    if not billing_posting_service.auto_post_enabled():
        return None
    return billing_posting_service.post_payment(payment=payment, user=user)


def _quantise(value):
    return Decimal(value).quantize(Decimal("0.0001"))


def _record_allocation_event(*, payment, invoice, allocation_id, action, before, after, user,
                             revision_before, revision_after, reason=""):
    PaymentAllocationEvent.objects.create(
        payment=payment, invoice=invoice, allocation_id_snapshot=allocation_id,
        action=action, amount_before=before, amount_after=after, reason=reason, actor=user,
        revision_before=revision_before, revision_after=revision_after,
        actor_id_snapshot=user.pk if user else None,
        actor_username_snapshot=user.get_username() if user else "",
    )


def payment_has_dependencies(payment):
    """Check for the records that require an audited receipt correction."""
    from apps.billing.models import OnlinePaymentAttempt
    from apps.finance.models import JournalEntry

    return (PaymentAllocation.objects.filter(payment=payment).exists()
            or PaymentAllocationEvent.objects.filter(payment=payment).exists()
            or OnlinePaymentAttempt.objects.filter(payment=payment).exists()
            or JournalEntry.objects.filter(reference=payment.number).exists())


@transaction.atomic
def delete_unlinked_payment(*, payment, user=None):
    """Soft-delete only a receipt with no dependent financial records."""
    if payment._state.db not in (None, "default"):
        raise BillingError("unsupported_receipt_delete", "Use the billing service on the receipt's database.")
    locked = Payment.objects.select_for_update().filter(pk=payment.pk).first()
    if locked is None:
        raise BillingError("payment_not_found", "That receipt is no longer available.")
    if payment_has_dependencies(locked):
        raise BillingError("payment_has_dependencies",
            "This receipt has allocations, an online-payment link or ledger entries. Refer it for an audited correction.")
    # Call the base soft-delete implementation after the locked dependency
    # checks; Payment.delete delegates to this service to protect direct calls.
    from apps.core.models import SoftDeleteModel
    locked._allow_billing_soft_delete = True
    try:
        SoftDeleteModel.delete(locked, deleted_by=user)
    finally:
        del locked._allow_billing_soft_delete
    return locked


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
    tender_currency=None,
    user=None,
):
    """
    Record money received, optionally allocating it across invoices in one call.

    `allocations` is [{invoice: <id>, amount: <decimal>}, ...]. Omit it to take
    the money as an unallocated credit on the learner's account — something
    legacy could not represent at all, because a payment only existed *inside* a
    fee's JSON blob and therefore had to belong to exactly one fee.

    `amount` is always expressed in `tender_currency`. When that is a non-base
    currency the payment stores what was tendered *and* the exact rate row used,
    and `Payment.amount` becomes the base-currency equivalent — because invoices,
    allocations and balances are all denominated in the base currency.
    """
    amount = _quantise(amount)
    if amount <= ZERO:
        raise BillingError("amount_not_positive", "A payment must be greater than zero.")

    received_on = received_on or timezone.localdate()

    base_amount = amount
    tender_amount = None
    rate_row = None
    if tender_currency is not None and not tender_currency.is_base:
        # Convert at the rate in force on the day the money was received — not the
        # day the report is run. Legacy re-looked-up the rate at report time with
        # no date filter at all, so historical figures moved every time somebody
        # entered a new rate.
        try:
            rate_row = currency_service.rate_row_on(tender_currency, received_on)
            base_amount = _quantise(
                currency_service.to_base(amount, tender_currency, received_on)
            )
        except currency_service.NoRateAvailable as exc:
            raise BillingError("no_exchange_rate", str(exc)) from exc
        if base_amount <= ZERO:
            raise BillingError(
                "amount_not_positive",
                "That amount converts to zero in the base currency.",
            )
        tender_amount = amount
    else:
        tender_currency = None

    payment = Payment.objects.create(
        number=numbering_service.allocate("fee_receipt"),
        learner=learner,
        amount=base_amount,
        method=method,
        received_on=received_on,
        reference=reference,
        note=note,
        received_by=received_by or user,
        tender_currency=tender_currency,
        tender_amount=tender_amount,
        exchange_rate=rate_row,
        created_by=user,
        updated_by=user,
    )

    _post_to_ledger_payment(payment=payment, user=user)

    for entry in allocations or []:
        allocate(
            payment=payment,
            invoice_id=entry["invoice"],
            amount=entry["amount"],
            user=user,
        )

    # Module 25. Raised only if the school has switched the rule on, and it can
    # never break the receipt: `notify()` swallows its own failures, because a
    # misconfigured SMS gateway must not roll back money that was taken.
    from apps.messaging.services import notification_service

    notification_service.fee_payment_received(payment=payment, user=user)

    return payment


@transaction.atomic
def allocate(*, payment, invoice_id, amount, user=None, merge_existing=True, reason=""):
    """Apply part of a payment to one invoice, bounded on both sides."""
    amount = _quantise(amount)
    if amount <= ZERO:
        raise BillingError("amount_not_positive", "An allocation must be greater than zero.")
    if not isinstance(reason, str) or len(reason.strip()) > 500:
        raise BillingError("invalid_allocation_reason", "The allocation reason must be text of up to 500 characters.")
    reason = reason.strip()

    # Lock the receipt before the invoice: competing allocations to different
    # invoices must not both spend the same unallocated receipt balance.
    payment = Payment.objects.select_for_update().filter(pk=payment.pk).first()
    if payment is None:
        raise BillingError("payment_not_found", "That receipt is no longer available.")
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
    if existing and not merge_existing:
        raise BillingError("allocation_exists", "This receipt already has an allocation for that invoice.")
    if existing:
        before = existing.amount
        previous_revision = existing.revision
        existing.amount = _quantise(existing.amount + amount)
        existing.revision += 1
        existing.updated_by = user
        existing.save(update_fields=["amount", "revision", "updated_by", "updated_at"])
        allocation = existing
        action = "changed"
    else:
        before = None
        previous_revision = None
        allocation = PaymentAllocation.objects.create(
            payment=payment,
            invoice=invoice,
            amount=amount,
            created_by=user,
            updated_by=user,
        )
        action = "created"

    recalculate_invoice(invoice)
    _record_allocation_event(payment=payment, invoice=invoice, allocation_id=allocation.pk,
                             action=action, before=before, after=allocation.amount, user=user, reason=reason,
                             revision_before=previous_revision, revision_after=allocation.revision)
    return allocation


@transaction.atomic
def change_allocation_amount(*, allocation, amount, user=None, reason="", expected_revision=None):
    """Change an allocation without overspending the receipt or invoice."""
    amount = _quantise(amount)
    if amount <= ZERO:
        raise BillingError("amount_not_positive", "An allocation must be greater than zero.")
    if not isinstance(reason, str):
        raise BillingError("correction_reason_required", "Provide a correction reason of up to 500 characters.")
    reason = reason.strip()
    if len(reason) > 500 or (user is not None and not reason):
        raise BillingError("correction_reason_required", "Provide a correction reason of up to 500 characters.")
    if user is not None and expected_revision is None:
        raise BillingError("allocation_revision_required", "Reload the allocation before making a correction.")
    expected_revision = allocation.revision if expected_revision is None else expected_revision
    payment = Payment.objects.select_for_update().filter(pk=allocation.payment_id).first()
    if payment is None:
        raise BillingError("payment_not_found", "That receipt is no longer available.")
    invoice = Invoice.objects.select_for_update().filter(pk=allocation.invoice_id).first()
    if invoice is None:
        raise BillingError("invoice_not_found", "That invoice does not exist.")
    current = PaymentAllocation.objects.select_for_update().filter(pk=allocation.pk, payment=payment, invoice=invoice).first()
    if current is None or current.revision != expected_revision:
        raise BillingError("allocation_changed", "This allocation changed; refresh and try again.")
    if invoice.status == InvoiceStatus.CANCELLED:
        raise BillingError("invoice_cancelled", "Money cannot be allocated to a cancelled invoice.")
    if invoice.enrolment.learner_id != payment.learner_id:
        raise BillingError("learner_mismatch", "That invoice belongs to a different learner.")
    if amount > payment.unallocated + current.amount:
        raise BillingError("exceeds_payment", "The receipt does not have enough available credit.")
    if amount > invoice.total - invoice.amount_paid + current.amount:
        raise BillingError("exceeds_invoice_balance", "The amount exceeds the invoice balance.")
    if amount == current.amount:
        return current
    before = current.amount
    previous_revision = current.revision
    current.amount = amount
    current.revision += 1
    current.updated_by = user
    current.save(update_fields=["amount", "revision", "updated_by", "updated_at"])
    recalculate_invoice(invoice)
    _record_allocation_event(payment=payment, invoice=invoice, allocation_id=current.pk,
                             action="changed", before=before, after=current.amount, reason=reason, user=user,
                             revision_before=previous_revision, revision_after=current.revision)
    return current


@transaction.atomic
def auto_allocate(*, payment, user=None):
    """
    Spread a payment across the learner's outstanding invoices, oldest first.

    A convenience the legacy system had no way to offer — allocation did not
    exist as a concept, so a cashier had to pick one fee and pay into it.
    """
    # Keep the same lock order as manual allocation and reversal.
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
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
def reverse_allocation(*, allocation, user=None, reason="", expected_revision=None):
    """
    Undo an allocation, returning the money to the payment as unallocated credit.

    The allocation row is removed rather than negated, because it is a link, not
    a ledger entry — the Payment itself is the immutable financial record and is
    never deleted.
    """
    if not isinstance(reason, str):
        raise BillingError("correction_reason_required", "Provide a correction reason of up to 500 characters.")
    reason = reason.strip()
    if len(reason) > 500 or (user is not None and not reason):
        raise BillingError("correction_reason_required", "Provide a correction reason of up to 500 characters.")
    if user is not None and expected_revision is None:
        raise BillingError("allocation_revision_required", "Reload the allocation before reversing it.")
    expected_revision = allocation.revision if expected_revision is None else expected_revision
    payment = Payment.objects.select_for_update().filter(pk=allocation.payment_id).first()
    if payment is None:
        raise BillingError("payment_not_found", "That receipt is no longer available.")
    invoice = Invoice.objects.select_for_update().filter(pk=allocation.invoice_id).first()
    if invoice is None:
        raise BillingError("invoice_not_found", "That invoice is no longer available.")
    current = PaymentAllocation.objects.select_for_update().filter(
        pk=allocation.pk, payment=payment, invoice=invoice
    ).first()
    if current is None or current.revision != expected_revision:
        raise BillingError("allocation_changed", "This allocation changed; refresh and try again.")
    _record_allocation_event(payment=payment, invoice=invoice, allocation_id=current.pk,
                             action="reversed", before=current.amount, after=None, reason=reason, user=user,
                             revision_before=current.revision, revision_after=None)
    current.delete()
    recalculate_invoice(invoice)
    return invoice


def receipt(payment):
    """
    Everything needed to print or render a receipt.

    When the money was tendered in another currency the receipt shows both
    figures and the rate used — read off the payment row, never re-looked-up.
    Legacy re-queried `bank_rates` at print time with no date filter, so
    reprinting an old receipt produced a different amount.
    """
    allocations = payment.allocations.select_related("invoice__term").all()
    return {
        "number": payment.number,
        "learner": payment.learner.full_name,
        "admission_no": payment.learner.admission_no,
        "received_on": payment.received_on,
        "amount": payment.amount,
        "tender_currency": (
            payment.tender_currency.code if payment.tender_currency_id else None
        ),
        "tender_amount": payment.tender_amount,
        "rate_applied": (
            payment.exchange_rate.rate if payment.exchange_rate_id else None
        ),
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
