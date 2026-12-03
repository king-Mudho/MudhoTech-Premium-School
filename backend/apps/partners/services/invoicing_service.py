"""
Trade invoicing — sales to customers, purchases from suppliers.

The arithmetic lives here, once, for both directions. Legacy wrote it twice and
got it wrong both times, in opposite directions:

* `Customer::customer_invoice()` — `$total_amount = $price - ($price *
  $discount/100)`. **Quantity is collected, stored, and never multiplied.** Ten
  units at 100 invoice as 100.
* `Supplier::supplier_invoice()` — `$total_amount = ($quantity*$price) -
  ($price * $discount/100)`. **The discount is taken off the unit price, not the
  line**, so ten units at 100 with 10% off come to 990 instead of 900.

BR-PTR-001  A line total is (quantity × price) less a discount on that product.
BR-PTR-002  An invoice has a header; its lines belong to it.
BR-PTR-003  Invoice numbers come from a sequence, not a row count.
BR-PTR-004  Totals are recalculated from lines, never typed in.
BR-PTR-005  A discount cannot exceed the line.
BR-PTR-006  An issued invoice's lines cannot be changed.
BR-PTR-007  An invoice with payments against it cannot be cancelled.
BR-PTR-008  A trade invoice posts to the ledger.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum

from apps.core.fields import ZERO
from apps.partners.models import (
    InvoiceKind,
    InvoiceStatus,
    PartnerInvoice,
    PartnerInvoiceLine,
)
from apps.schoolsettings.services import numbering_service

QUANTUM = Decimal("0.0001")

#: Default control accounts, from the seeded chart.
TRADE_RECEIVABLE = "1250"
TRADE_PAYABLE = "2000"
TRADE_SALES = "4300"
PURCHASES = "5600"


class PartnerError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _q(value) -> Decimal:
    return Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_UP)


def compute_line(*, quantity, unit_price, discount_percent=ZERO) -> dict:
    """
    The one calculation. Both invoice kinds and the UI preview use it.

        gross    = quantity × unit_price
        discount = gross × discount_percent / 100
        total    = gross − discount

    Note what this is *not*: it is not `price − discount` (which drops the
    quantity), and the discount is not taken off the unit price (which
    under-applies it by a factor of the quantity). Legacy did one of those on
    each side.
    """
    quantity = _q(quantity)
    unit_price = _q(unit_price)
    discount_percent = _q(discount_percent)

    if quantity <= ZERO:
        raise PartnerError("quantity_not_positive", "A line needs a quantity above zero.")
    if unit_price < ZERO:
        raise PartnerError("negative_price", "A unit price cannot be negative.")
    if discount_percent < ZERO or discount_percent > Decimal(100):
        raise PartnerError(
            "discount_out_of_range", "A discount must be between 0 and 100 percent."
        )

    gross = _q(quantity * unit_price)
    discount = _q(gross * discount_percent / Decimal(100))
    return {
        "quantity": quantity,
        "unit_price": unit_price,
        "discount_percent": discount_percent,
        "gross": gross,
        "discount_amount": discount,
        "line_total": _q(gross - discount),
    }


@transaction.atomic
def recalculate(invoice: PartnerInvoice) -> PartnerInvoice:
    """
    Re-derive the header totals from the lines.

    Aggregated against the database rather than through `invoice.lines.all()`,
    which returns a stale prefetch cache when the invoice arrived from a
    queryset that prefetched — the defect caught in module 7.
    """
    totals = PartnerInvoiceLine.objects.filter(invoice=invoice).aggregate(
        gross=Sum("gross"), discount=Sum("discount_amount"), total=Sum("line_total")
    )
    invoice.subtotal = totals["gross"] or ZERO
    invoice.discount_total = totals["discount"] or ZERO
    invoice.total = totals["total"] or ZERO

    paid = invoice.allocations.aggregate(t=Sum("amount"))["t"] or ZERO
    invoice.amount_paid = paid

    if invoice.status not in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED):
        if paid >= invoice.total and invoice.total > ZERO:
            invoice.status = InvoiceStatus.PAID
        elif paid > ZERO:
            invoice.status = InvoiceStatus.PART_PAID
        else:
            invoice.status = InvoiceStatus.ISSUED

    invoice.save(
        update_fields=[
            "subtotal", "discount_total", "total", "amount_paid", "status", "updated_at"
        ]
    )
    return invoice


@transaction.atomic
def create_invoice(
    *,
    partner,
    kind,
    invoice_date,
    lines,
    due_date=None,
    partner_reference="",
    description="",
    currency=None,
    account=None,
    cost_centre=None,
    issue=True,
    user=None,
) -> PartnerInvoice:
    """
    Create a trade invoice with its lines, in one transaction.

    `lines` is [{description, quantity, unit_price, discount_percent?}, ...].

    Legacy wrote one row per line with the header fields copied onto each, plus a
    duplicate into a global `tempsup_invoice` table that `delete_temp()` cleared
    for everybody with `empty_table()`.
    """
    if kind == InvoiceKind.SALES and not partner.is_customer:
        raise PartnerError(
            "not_a_customer", f"{partner.name} is not marked as a customer."
        )
    if kind == InvoiceKind.PURCHASE and not partner.is_supplier:
        raise PartnerError(
            "not_a_supplier", f"{partner.name} is not marked as a supplier."
        )
    if not partner.is_active:
        raise PartnerError("partner_inactive", f"{partner.name} is not active.")
    if not lines:
        raise PartnerError("no_lines", "An invoice needs at least one line.")

    computed = [compute_line(**{k: v for k, v in line.items() if k != "description"})
                | {"description": line["description"]}
                for line in lines]

    if due_date is None:
        due_date = invoice_date + timedelta(days=partner.payment_terms_days)
    if due_date < invoice_date:
        raise PartnerError(
            "due_before_issue", "An invoice cannot fall due before it is issued."
        )

    invoice = PartnerInvoice.objects.create(
        number=numbering_service.allocate(
            "sales_invoice" if kind == InvoiceKind.SALES else "purchase_invoice"
        ),
        kind=kind,
        partner=partner,
        partner_reference=partner_reference,
        invoice_date=invoice_date,
        due_date=due_date,
        currency=currency or partner.currency,
        description=description,
        account=account,
        cost_centre=cost_centre,
        status=InvoiceStatus.ISSUED if issue else InvoiceStatus.DRAFT,
        created_by=user,
        updated_by=user,
    )
    PartnerInvoiceLine.objects.bulk_create(
        [
            PartnerInvoiceLine(
                invoice=invoice,
                sequence=index,
                created_by=user,
                updated_by=user,
                **line,
            )
            for index, line in enumerate(computed)
        ]
    )
    recalculate(invoice)

    if issue:
        _post_invoice(invoice=invoice, user=user)

    invoice.refresh_from_db()
    return invoice


@transaction.atomic
def issue_invoice(*, invoice, user=None) -> PartnerInvoice:
    """Move a draft to issued, and post it."""
    if invoice.status != InvoiceStatus.DRAFT:
        raise PartnerError(
            "not_a_draft", f"{invoice.number} is already {invoice.get_status_display().lower()}."
        )
    if not invoice.lines.exists():
        raise PartnerError("no_lines", "An invoice needs at least one line.")

    invoice.status = InvoiceStatus.ISSUED
    invoice.updated_by = user
    invoice.save(update_fields=["status", "updated_by", "updated_at"])
    recalculate(invoice)
    _post_invoice(invoice=invoice, user=user)
    invoice.refresh_from_db()
    return invoice


@transaction.atomic
def add_line(*, invoice, description, quantity, unit_price, discount_percent=ZERO, user=None):
    """
    BR-PTR-006 — lines can only change while the invoice is a draft.

    Legacy allowed any row to be edited at any time, and since a "row" *was* a
    line with the header copied onto it, editing one line could silently change
    the invoice's date or customer for that line alone.
    """
    if invoice.status != InvoiceStatus.DRAFT:
        raise PartnerError(
            "invoice_not_draft",
            f"{invoice.number} has been issued. Raise a credit note rather than "
            "changing its lines.",
        )
    line = PartnerInvoiceLine.objects.create(
        invoice=invoice,
        description=description,
        sequence=invoice.lines.count(),
        created_by=user,
        updated_by=user,
        **compute_line(
            quantity=quantity, unit_price=unit_price, discount_percent=discount_percent
        ),
    )
    recalculate(invoice)
    return line


@transaction.atomic
def remove_line(*, invoice, line_id):
    if invoice.status != InvoiceStatus.DRAFT:
        raise PartnerError(
            "invoice_not_draft", f"{invoice.number} has been issued."
        )
    deleted, _ = PartnerInvoiceLine.objects.filter(
        invoice=invoice, pk=line_id
    ).delete()
    if not deleted:
        raise PartnerError("line_not_found", "That line is not on this invoice.")
    recalculate(invoice)


@transaction.atomic
def cancel_invoice(*, invoice, user=None) -> PartnerInvoice:
    """
    BR-PTR-007. An invoice with money against it is not cancelled — the money
    has to be unallocated first, so the settlement is never orphaned.
    """
    # Lock first: allocation locks the invoice too, so money cannot land on it
    # between the check below and the save.
    invoice = PartnerInvoice.objects.select_for_update().get(pk=invoice.pk)
    if invoice.status == InvoiceStatus.CANCELLED:
        return invoice
    if invoice.amount_paid > ZERO:
        raise PartnerError(
            "invoice_has_payments",
            f"{invoice.number} has {invoice.amount_paid} allocated against it. "
            "Reverse the allocation before cancelling.",
        )

    if invoice.journal_entry_id:
        # Reverse the posting rather than deleting it — module 9's rule.
        from apps.finance.services import posting_service

        posting_service.reverse_entry(entry=invoice.journal_entry, user=user)

    invoice.status = InvoiceStatus.CANCELLED
    invoice.updated_by = user
    invoice.save(update_fields=["status", "updated_by", "updated_at"])
    return invoice


def _post_invoice(*, invoice, user=None):
    """
    Post a trade invoice to the ledger.

        Sales     Dr Trade Receivable   Cr Income
        Purchase  Dr Expense            Cr Trade Payable

    Legacy posted nothing at all — `gl_account` was an account *name* on the row
    and no code ever acted on it.
    """
    from apps.finance.models import Account
    from apps.finance.services import posting_service
    from apps.finance.services.posting_service import FinanceError

    if invoice.total <= ZERO:
        return None

    def account(code):
        obj = Account.objects.filter(code=code, is_active=True).first()
        if obj is None:
            raise PartnerError(
                "chart_not_configured",
                f"Account {code} is missing from the chart of accounts.",
            )
        return obj

    if invoice.kind == InvoiceKind.SALES:
        control = account(TRADE_RECEIVABLE)
        income_or_expense = invoice.account or account(TRADE_SALES)
        lines = [
            {"account": control, "debit": invoice.total, "sequence": 0},
            {
                "account": income_or_expense,
                "credit": invoice.total,
                "sequence": 1,
                "cost_centre": invoice.cost_centre,
            },
        ]
    else:
        control = account(TRADE_PAYABLE)
        income_or_expense = invoice.account or account(PURCHASES)
        lines = [
            {
                "account": income_or_expense,
                "debit": invoice.total,
                "sequence": 0,
                # The expense line carries the dimension; the payable does not.
                # Booking both sides to a cost centre would double-count it.
                "cost_centre": invoice.cost_centre,
            },
            {"account": control, "credit": invoice.total, "sequence": 1},
        ]

    try:
        entry = posting_service.create_entry(
            entry_date=invoice.invoice_date,
            narration=(
                f"{invoice.get_kind_display()} {invoice.number} — {invoice.partner.name}"
            )[:400],
            reference=invoice.number,
            lines=lines,
            user=user,
        )
    except FinanceError as exc:
        raise PartnerError(exc.code, exc.message) from exc

    invoice.journal_entry = entry
    invoice.save(update_fields=["journal_entry", "updated_at"])
    return entry


# ------------------------------------------------------------------ reporting


def statement(*, partner, date_from=None, date_to=None):
    """
    One statement for a partner, covering both directions.

    Legacy split a party that both bought and sold into two records in two
    tables, so it had two half-statements that could not be combined.
    """
    invoices = partner.invoices.exclude(status=InvoiceStatus.DRAFT)
    settlements = partner.settlements.all()
    if date_from:
        invoices = invoices.filter(invoice_date__gte=date_from)
        settlements = settlements.filter(settled_on__gte=date_from)
    if date_to:
        invoices = invoices.filter(invoice_date__lte=date_to)
        settlements = settlements.filter(settled_on__lte=date_to)

    rows = []
    for invoice in invoices:
        # A sales invoice increases what the partner owes us; a purchase
        # invoice increases what we owe them.
        sign = 1 if invoice.kind == InvoiceKind.SALES else -1
        rows.append(
            {
                "date": invoice.invoice_date,
                "kind": invoice.get_kind_display(),
                "reference": invoice.number,
                "description": invoice.description or invoice.partner_reference,
                "amount": invoice.total * sign,
                "status": invoice.status,
            }
        )
    for settlement in settlements:
        sign = -1 if settlement.kind == "receipt" else 1
        rows.append(
            {
                "date": settlement.settled_on,
                "kind": settlement.get_kind_display(),
                "reference": settlement.number,
                "description": settlement.reference or settlement.note,
                "amount": settlement.amount * sign,
                "status": "settled",
            }
        )

    rows.sort(key=lambda row: (row["date"], row["reference"]))
    running = ZERO
    for row in rows:
        running += row["amount"]
        row["balance"] = running

    return {
        "partner": {"id": partner.pk, "code": partner.code, "name": partner.name},
        "date_from": date_from,
        "date_to": date_to,
        "rows": rows,
        "closing_balance": running,
    }


def outstanding(*, kind=None, as_of=None):
    """
    Unpaid invoices, aged. Positive balance means still owing.

    Legacy had no ageing at all — and no due date to age against.
    """
    from django.utils import timezone

    as_of = as_of or timezone.localdate()
    invoices = (
        PartnerInvoice.objects.select_related("partner")
        .exclude(status__in=(InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED, InvoiceStatus.PAID))
        .order_by("due_date", "number")
    )
    if kind:
        invoices = invoices.filter(kind=kind)

    rows = []
    total = ZERO
    for invoice in invoices:
        balance = invoice.balance
        if balance <= ZERO:
            continue
        days = (as_of - invoice.due_date).days if invoice.due_date else 0
        rows.append(
            {
                "invoice": invoice.pk,
                "number": invoice.number,
                "kind": invoice.kind,
                "partner": invoice.partner.name,
                "invoice_date": invoice.invoice_date,
                "due_date": invoice.due_date,
                "total": invoice.total,
                "paid": invoice.amount_paid,
                "balance": balance,
                "days_overdue": max(days, 0),
                "bucket": (
                    "current" if days <= 0
                    else "1-30" if days <= 30
                    else "31-60" if days <= 60
                    else "61-90" if days <= 90
                    else "90+"
                ),
            }
        )
        total += balance

    return {"as_of": as_of, "kind": kind, "rows": rows, "total": total}
