"""
Invoicing: raising invoices from a fee structure and applying discounts.

BR-BIL-011  Invoices are term-scoped.
BR-BIL-015  One invoice per enrolment per term per structure.
BR-BIL-016  Totals are recomputed from lines and discounts, never trusted from input.
BR-BIL-017  A discount cannot reduce an invoice below zero.
BR-BIL-018  A paid or part-paid invoice cannot be silently restated.
BR-BIL-022  A discount cannot take an invoice below what has been paid on it.
BR-BIL-023  Cancelling an invoice reverses what it posted to the ledger.
"""

from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.billing.models import (
    Discount,
    DiscountKind,
    FeeStructure,
    Invoice,
    InvoiceDiscount,
    InvoiceLine,
    InvoiceStatus,
)
from apps.core.fields import ZERO
from apps.learners.models import Enrolment
from apps.schoolsettings.services import numbering_service


class BillingError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _quantise(value):
    return Decimal(value).quantize(Decimal("0.0001"))


@transaction.atomic
def recalculate_invoice(invoice):
    """
    BR-BIL-016. Totals always come from the rows, never from posted input.
    Legacy could not do this — with payments in a JSON blob there was no SUM.
    """
    # Aggregate against the database rather than iterating the related managers.
    # `invoice` frequently arrives from a queryset that used prefetch_related,
    # in which case `invoice.lines.all()` / `invoice.discounts.all()` return the
    # PREFETCHED cache — which is stale the moment a line or discount is added,
    # silently producing a zero discount total and a wrong invoice.
    subtotal = (
        InvoiceLine.objects.filter(invoice=invoice).aggregate(t=Sum("amount"))["t"]
        or ZERO
    )
    discount_total = (
        InvoiceDiscount.objects.filter(invoice=invoice).aggregate(t=Sum("amount"))["t"]
        or ZERO
    )

    # BR-BIL-017
    if discount_total > subtotal:
        discount_total = subtotal

    invoice.subtotal = _quantise(subtotal)
    invoice.discount_total = _quantise(discount_total)
    invoice.total = _quantise(subtotal - discount_total)

    invoice.status = _derive_status(invoice)
    invoice.save(
        update_fields=["subtotal", "discount_total", "total", "status", "updated_at"]
    )
    return invoice


def _locked(invoice):
    locked = Invoice.objects.select_for_update().filter(pk=invoice.pk).first()
    if locked is None:
        raise BillingError("invoice_not_found", "That invoice does not exist.")
    return locked


def _derive_status(invoice):
    """
    BR-BIL-019. Status is derived from money, not stored as free text. Legacy had
    no status at all — "paid" was whatever a report computed at the time.
    """
    if invoice.status == InvoiceStatus.CANCELLED:
        return InvoiceStatus.CANCELLED
    paid = invoice.amount_paid
    if paid <= ZERO:
        return InvoiceStatus.ISSUED
    if paid >= invoice.total:
        return InvoiceStatus.PAID
    return InvoiceStatus.PART_PAID



def _post_to_ledger(kind, *, user=None, **kwargs):
    """
    Mirror a billing document into the General Ledger.

    Off unless the school has switched auto-posting on (`FinanceSettings`), and
    inside the caller's transaction when it is on — so a posting failure rolls
    the invoice or receipt back with it rather than leaving the two sets of books
    disagreeing. That is BR-FIN-041, and it is the failure mode legacy lived in
    permanently: its ledger simply never received anything at all.
    """
    from apps.finance.services import billing_posting_service

    if not billing_posting_service.auto_post_enabled():
        return None
    poster = {
        "invoice": billing_posting_service.post_invoice,
        "payment": billing_posting_service.post_payment,
        "discount": billing_posting_service.post_discount,
    }[kind]
    return poster(user=user, **kwargs)


@transaction.atomic
def raise_invoice(*, enrolment, structure, issued_on=None, due_on=None, user=None):
    """
    Create an invoice for one learner from a fee structure.

    Every structure line becomes an invoice line, with the amount copied — so a
    later change to the structure cannot restate an already-issued invoice.
    """
    if structure.term.year_id != enrolment.academic_year_id:
        raise BillingError(
            "term_year_mismatch",
            "The fee structure's term does not belong to the learner's academic year.",
        )

    if structure.class_level_id and (
        structure.class_level_id != enrolment.class_section.class_level_id
    ):
        raise BillingError(
            "structure_not_for_class",
            f"{structure.name} does not apply to {enrolment.class_section.class_level.name}.",
        )

    if Invoice.all_objects.filter(
        enrolment=enrolment, term=structure.term, structure=structure
    ).exists():
        raise BillingError(
            "invoice_exists",
            f"{enrolment.learner.full_name} already has an invoice for "
            f"{structure.name} in {structure.term}.",
        )

    lines = list(structure.lines.select_related("fee_type"))
    if not lines:
        raise BillingError(
            "structure_empty", f"{structure.name} has no fee lines to invoice."
        )

    invoice = Invoice.objects.create(
        number=numbering_service.allocate("fee_invoice"),
        enrolment=enrolment,
        academic_year=structure.academic_year,
        term=structure.term,
        structure=structure,
        issued_on=issued_on or timezone.localdate(),
        due_on=due_on,
        created_by=user,
        updated_by=user,
    )

    InvoiceLine.objects.bulk_create(
        [
            InvoiceLine(
                invoice=invoice,
                fee_type=line.fee_type,
                description=line.fee_type.name,
                amount=line.amount,
                created_by=user,
                updated_by=user,
            )
            for line in lines
        ]
    )

    recalculate_invoice(invoice)
    _post_to_ledger("invoice", invoice=invoice, user=user)
    invoice.refresh_from_db()
    return invoice


@transaction.atomic
def raise_invoices_for_class(
    *, structure, class_section, issued_on=None, due_on=None, user=None
):
    """
    Bulk-invoice a whole class. Skips learners who already have this invoice, so
    re-running is safe — the same idempotence rule as promotion (BR-LRN-015).
    """
    enrolments = Enrolment.objects.filter(
        academic_year=structure.academic_year,
        class_section=class_section,
        is_active=True,
        learner__is_active=True,
    ).select_related("learner", "class_section__class_level")

    raised, skipped = [], []
    for enrolment in enrolments:
        try:
            invoice = raise_invoice(
                enrolment=enrolment,
                structure=structure,
                issued_on=issued_on,
                due_on=due_on,
                user=user,
            )
            raised.append(invoice.pk)
        except BillingError as exc:
            skipped.append({"enrolment": enrolment.pk, "reason": exc.code})

    return {"raised": len(raised), "skipped": len(skipped), "skipped_details": skipped}


@transaction.atomic
def apply_discount(*, invoice, discount, note="", user=None):
    """
    BR-BIL-006 (Deprecate). Legacy never applied discounts at all:
    `Studentfee::addstudentfee()` passed an undefined `$student_fees_discount_id`
    to `fee_deposit()`, so the branch setting `status = 'applied'` never ran.
    """
    # Lock and re-read: the caller's copy may predate a charge or an allocation,
    # and a payment allocated meanwhile must not be left above the new total.
    invoice = _locked(invoice)
    if invoice.status == InvoiceStatus.CANCELLED:
        raise BillingError("invoice_cancelled", "This invoice has been cancelled.")

    if InvoiceDiscount.objects.filter(invoice=invoice, discount=discount).exists():
        raise BillingError(
            "discount_already_applied", "That discount is already on this invoice."
        )

    if discount.kind == DiscountKind.PERCENT:
        amount = invoice.subtotal * discount.value / Decimal("100")
    else:
        amount = discount.value

    # BR-BIL-017 — never take an invoice below zero.
    remaining = invoice.subtotal - invoice.discount_total
    amount = min(_quantise(amount), remaining) if remaining > ZERO else ZERO
    if amount <= ZERO:
        raise BillingError(
            "discount_has_no_effect",
            "This invoice is already fully discounted.",
        )

    # BR-BIL-022 — a discount cannot leave paid money allocated to nothing.
    outstanding = invoice.total - invoice.amount_paid
    if amount > outstanding:
        raise BillingError(
            "discount_exceeds_balance",
            f"Invoice {invoice.number} has only {outstanding} outstanding, less than the "
            f"{amount} discount. Reduce the payment allocated to it first; the money "
            "then stays on the learner's account as credit.",
        )

    InvoiceDiscount.objects.create(
        invoice=invoice,
        discount=discount,
        amount=amount,
        note=note,
        created_by=user,
        updated_by=user,
    )
    recalculate_invoice(invoice)

    # Dr Discounts Allowed, Cr Accounts Receivable — the discount reduces what
    # the learner owes, so the control account has to move with it or it stops
    # agreeing with the outstanding total.
    _post_to_ledger(
        "discount", invoice=invoice, amount=amount, note=note or discount.name, user=user
    )

    invoice.refresh_from_db()
    return invoice


@transaction.atomic
def add_charge(
    *, invoice, fee_type, amount, description="", income_code=None, user=None
):
    """
    Add one charge to an existing invoice, and post the delta.

    Used by modules that bill a per-learner amount which no class-wide fee
    structure can express — transport fares are the first. Legacy's answer was a
    **parallel fee table** (`student_transport_fees`, with three `float(10,2)`
    money columns and a `varchar(50)` date) that the fee ledger knew nothing
    about, so a learner had two balances and neither was complete.

    `income_code` names the account the credit goes to, so a fare is not buried
    in tuition income; it defaults to fee income.
    """
    from apps.finance.services import billing_posting_service

    if invoice.status == InvoiceStatus.CANCELLED:
        raise BillingError("invoice_cancelled", "This invoice has been cancelled.")

    amount = _quantise(amount)
    if amount <= ZERO:
        raise BillingError(
            "amount_not_positive", "A charge must be above zero."
        )

    line = InvoiceLine.objects.create(
        invoice=invoice,
        fee_type=fee_type,
        description=description or fee_type.name,
        amount=amount,
        created_by=user,
        updated_by=user,
    )
    recalculate_invoice(invoice)

    if billing_posting_service.auto_post_enabled():
        billing_posting_service.post_invoice_charge(
            invoice=invoice,
            amount=amount,
            income_code=income_code or billing_posting_service.FEE_INCOME,
            note=description or fee_type.name,
            user=user,
        )

    invoice.refresh_from_db()
    return line


@transaction.atomic
def cancel_invoice(*, invoice, user=None):
    """
    BR-BIL-018. An invoice with money against it cannot be cancelled — that would
    orphan the payment. Legacy had no status and hard-deleted rows.
    """
    # Lock first: allocation locks the invoice too, so money cannot land on it
    # between this check and the save.
    invoice = _locked(invoice)
    if invoice.status == InvoiceStatus.CANCELLED:
        return invoice
    if invoice.amount_paid > ZERO:
        raise BillingError(
            "invoice_has_payments",
            "This invoice has payments allocated to it and cannot be cancelled.",
        )
    invoice.status = InvoiceStatus.CANCELLED
    invoice.updated_by = user
    invoice.save(update_fields=["status", "updated_by", "updated_at"])

    # BR-BIL-023 — take it out of the ledger as well, or the receivable control
    # keeps an amount nobody owes.
    from apps.finance.services import billing_posting_service
    from apps.finance.services.posting_service import FinanceError

    try:
        billing_posting_service.reverse_invoice(invoice=invoice, user=user)
    except FinanceError as exc:
        raise BillingError(exc.code, f"The invoice was not cancelled: {exc.message}") from exc
    return invoice


def learner_statement(*, learner, academic_year=None, term=None):
    """
    Everything a learner owes and has paid.

    BR-BIL-004. Legacy's equivalent read `amount_detail['amount']` at the top
    level of the JSON blob, but payments were nested under `inv_no` keys — so
    `isset()` was always false, paid was always 0, and every learner appeared to
    owe the full fee regardless of what they had paid.
    """
    invoices = (
        Invoice.objects.filter(enrolment__learner=learner)
        .exclude(status=InvoiceStatus.CANCELLED)
        .select_related("term", "academic_year", "structure")
        .prefetch_related("lines__fee_type", "discounts__discount", "allocations")
    )
    if academic_year:
        invoices = invoices.filter(academic_year=academic_year)
    if term:
        invoices = invoices.filter(term=term)

    rows, total_billed, total_paid = [], ZERO, ZERO
    for invoice in invoices:
        paid = invoice.amount_paid
        total_billed += invoice.total
        total_paid += paid
        rows.append(
            {
                "invoice": invoice.pk,
                "number": invoice.number,
                "term": invoice.term.name,
                "issued_on": invoice.issued_on,
                "due_on": invoice.due_on,
                "subtotal": invoice.subtotal,
                "discount_total": invoice.discount_total,
                "total": invoice.total,
                "paid": paid,
                "balance": invoice.total - paid,
                "status": invoice.status,
            }
        )

    from apps.billing.models import Payment

    unallocated = sum(
        (p.unallocated for p in Payment.objects.filter(learner=learner)), ZERO
    )

    return {
        "learner": learner.full_name,
        "admission_no": learner.admission_no,
        "invoices": rows,
        "total_billed": total_billed,
        "total_paid": total_paid,
        "balance": total_billed - total_paid,
        "unallocated_credit": unallocated,
    }


def outstanding_report(*, term=None, class_section=None, academic_year=None):
    """
    Who owes what. The report legacy got wrong.

    Computed from real rows: total minus SUM(allocations). Learners with a zero
    balance are excluded.
    """
    invoices = (
        Invoice.objects.exclude(status=InvoiceStatus.CANCELLED)
        .select_related(
            "enrolment__learner",
            "enrolment__class_section__class_level",
            "enrolment__class_section__section",
            "term",
        )
        .prefetch_related("allocations")
    )
    if term:
        invoices = invoices.filter(term=term)
    if academic_year:
        invoices = invoices.filter(academic_year=academic_year)
    if class_section:
        invoices = invoices.filter(enrolment__class_section=class_section)

    rows = []
    for invoice in invoices:
        balance = invoice.total - invoice.amount_paid
        if balance <= ZERO:
            continue
        rows.append(
            {
                "invoice": invoice.pk,
                "number": invoice.number,
                "learner": invoice.enrolment.learner.full_name,
                "admission_no": invoice.enrolment.learner.admission_no,
                "class_section": str(invoice.enrolment.class_section),
                "term": invoice.term.name,
                "total": invoice.total,
                "paid": invoice.amount_paid,
                "balance": balance,
                "due_on": invoice.due_on,
            }
        )

    return sorted(rows, key=lambda r: -r["balance"])
