"""
Settling trade invoices — receipts from customers, payments to suppliers.

Modelled on the Billing payment service built in module 7: a settlement is a row
with allocations, bounded on both sides. Legacy generated its receipt numbers
from `num_rows() + 1`, the same defect as BR-BIL-002 — delete a row and the next
receipt collides with an existing one.

BR-PTR-010  Settlement numbers come from a sequence.
BR-PTR-011  An allocation cannot exceed the settlement's unallocated amount.
BR-PTR-012  An allocation cannot exceed the invoice's outstanding balance.
BR-PTR-013  A settlement only allocates to its own partner's invoices.
BR-PTR-014  Money is never allocated to a draft or cancelled invoice.
BR-PTR-015  A settlement posts to the ledger.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from apps.core.fields import ZERO
from apps.partners.models import (
    InvoiceKind,
    InvoiceStatus,
    PartnerInvoice,
    PartnerSettlement,
    SettlementAllocation,
    SettlementKind,
)
from apps.partners.services.invoicing_service import (
    PartnerError,
    TRADE_PAYABLE,
    TRADE_RECEIVABLE,
    recalculate,
)
from apps.schoolsettings.services import numbering_service

QUANTUM = Decimal("0.0001")
CASH_ON_HAND = "1000"
BANK = "1100"


def _q(value) -> Decimal:
    return Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_UP)


@transaction.atomic
def settle(
    *,
    partner,
    kind,
    amount,
    settled_on=None,
    method="bank_transfer",
    reference="",
    note="",
    allocations=None,
    cash_account=None,
    post=True,
    user=None,
) -> PartnerSettlement:
    """
    Record money received from a customer or paid to a supplier.

    Omit `allocations` to hold it as an unallocated credit on the partner's
    account — something legacy could not represent, because a receipt was folded
    straight into a statement row.
    """
    amount = _q(amount)
    if amount <= ZERO:
        raise PartnerError("amount_not_positive", "A settlement must be above zero.")
    if kind == SettlementKind.RECEIPT and not partner.is_customer:
        raise PartnerError("not_a_customer", f"{partner.name} is not a customer.")
    if kind == SettlementKind.PAYMENT and not partner.is_supplier:
        raise PartnerError("not_a_supplier", f"{partner.name} is not a supplier.")

    settlement = PartnerSettlement.objects.create(
        number=numbering_service.allocate(
            "partner_receipt" if kind == SettlementKind.RECEIPT else "partner_payment"
        ),
        kind=kind,
        partner=partner,
        settled_on=settled_on or timezone.localdate(),
        amount=amount,
        method=method,
        reference=reference,
        note=note,
        cash_account=cash_account,
        recorded_by=user,
        created_by=user,
        updated_by=user,
    )

    for entry in allocations or []:
        allocate(
            settlement=settlement,
            invoice_id=entry["invoice"],
            amount=entry["amount"],
            user=user,
        )

    if post:
        _post_settlement(settlement=settlement, user=user)

    return settlement


@transaction.atomic
def allocate(*, settlement, invoice_id, amount, user=None):
    """Apply part of a settlement to one invoice, bounded on both sides."""
    amount = _q(amount)
    if amount <= ZERO:
        raise PartnerError("amount_not_positive", "An allocation must be above zero.")

    # Lock the invoice so two concurrent allocations cannot both read the same
    # balance and both succeed.
    invoice = (
        PartnerInvoice.objects.select_for_update()
        .filter(pk=invoice_id)
        .select_related("partner")
        .first()
    )
    if invoice is None:
        raise PartnerError("invoice_not_found", "That invoice does not exist.")

    # BR-PTR-014
    if invoice.status == InvoiceStatus.CANCELLED:
        raise PartnerError(
            "invoice_cancelled", "Money cannot be allocated to a cancelled invoice."
        )
    if invoice.status == InvoiceStatus.DRAFT:
        raise PartnerError(
            "invoice_is_draft", "Issue the invoice before allocating money to it."
        )

    # BR-PTR-013
    if invoice.partner_id != settlement.partner_id:
        raise PartnerError(
            "partner_mismatch", "That invoice belongs to a different partner."
        )

    # A receipt settles what a customer owes us; a payment settles what we owe a
    # supplier. Crossing them would net a sale against a purchase.
    expected_kind = (
        InvoiceKind.SALES
        if settlement.kind == SettlementKind.RECEIPT
        else InvoiceKind.PURCHASE
    )
    if invoice.kind != expected_kind:
        raise PartnerError(
            "wrong_invoice_kind",
            f"A {settlement.get_kind_display().lower()} cannot be allocated to a "
            f"{invoice.get_kind_display().lower()}.",
        )

    # BR-PTR-011
    if amount > settlement.unallocated:
        raise PartnerError(
            "exceeds_settlement",
            f"Only {settlement.unallocated} of {settlement.number} is unallocated.",
        )

    # BR-PTR-012
    if amount > invoice.balance:
        raise PartnerError(
            "exceeds_invoice_balance",
            f"{invoice.number} only has {invoice.balance} outstanding.",
        )

    existing = SettlementAllocation.objects.filter(
        settlement=settlement, invoice=invoice
    ).first()
    if existing:
        existing.amount = _q(existing.amount + amount)
        existing.updated_by = user
        existing.save(update_fields=["amount", "updated_by", "updated_at"])
        allocation = existing
    else:
        allocation = SettlementAllocation.objects.create(
            settlement=settlement,
            invoice=invoice,
            amount=amount,
            created_by=user,
            updated_by=user,
        )

    recalculate(invoice)
    return allocation


@transaction.atomic
def auto_allocate(*, settlement, user=None):
    """Spread a settlement across the partner's open invoices, oldest first."""
    remaining = settlement.unallocated
    if remaining <= ZERO:
        return {"allocated": ZERO, "invoices": []}

    expected_kind = (
        InvoiceKind.SALES
        if settlement.kind == SettlementKind.RECEIPT
        else InvoiceKind.PURCHASE
    )
    invoices = (
        PartnerInvoice.objects.select_for_update()
        .filter(partner=settlement.partner, kind=expected_kind)
        .exclude(status__in=(InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED, InvoiceStatus.PAID))
        .order_by("invoice_date", "id")
    )

    touched = []
    for invoice in invoices:
        if remaining <= ZERO:
            break
        take = min(remaining, invoice.balance)
        if take <= ZERO:
            continue
        allocate(
            settlement=settlement, invoice_id=invoice.pk, amount=take, user=user
        )
        touched.append(invoice.number)
        remaining -= take

    return {"allocated": settlement.allocated, "invoices": touched}


@transaction.atomic
def reverse_allocation(*, settlement, invoice_id):
    """Unallocate, returning the money to the partner's credit."""
    allocation = SettlementAllocation.objects.filter(
        settlement=settlement, invoice_id=invoice_id
    ).first()
    if allocation is None:
        raise PartnerError("allocation_not_found", "Nothing is allocated to that invoice.")
    invoice = allocation.invoice
    allocation.delete()
    recalculate(invoice)


def _post_settlement(*, settlement, user=None):
    """
        Receipt  Dr Cash/Bank        Cr Trade Receivable
        Payment  Dr Trade Payable    Cr Cash/Bank
    """
    from apps.finance.models import Account
    from apps.finance.services import posting_service
    from apps.finance.services.posting_service import FinanceError

    def account(code):
        obj = Account.objects.filter(code=code, is_active=True).first()
        if obj is None:
            raise PartnerError(
                "chart_not_configured",
                f"Account {code} is missing from the chart of accounts.",
            )
        return obj

    cash = settlement.cash_account or account(
        CASH_ON_HAND if settlement.method == "cash" else BANK
    )
    if settlement.kind == SettlementKind.RECEIPT:
        lines = [
            {"account": cash, "debit": settlement.amount, "sequence": 0},
            {"account": account(TRADE_RECEIVABLE), "credit": settlement.amount, "sequence": 1},
        ]
    else:
        lines = [
            {"account": account(TRADE_PAYABLE), "debit": settlement.amount, "sequence": 0},
            {"account": cash, "credit": settlement.amount, "sequence": 1},
        ]

    try:
        entry = posting_service.create_entry(
            entry_date=settlement.settled_on,
            narration=(
                f"{settlement.get_kind_display()} {settlement.number} — "
                f"{settlement.partner.name}"
            )[:400],
            reference=settlement.number,
            lines=lines,
            user=user,
        )
    except FinanceError as exc:
        raise PartnerError(exc.code, exc.message) from exc

    settlement.journal_entry = entry
    settlement.save(update_fields=["journal_entry", "updated_at"])
    return entry


def receipt(settlement):
    """Everything needed to print a settlement advice."""
    allocations = settlement.allocations.select_related("invoice").all()
    return {
        "number": settlement.number,
        "kind": settlement.get_kind_display(),
        "partner": settlement.partner.name,
        "partner_code": settlement.partner.code,
        "settled_on": settlement.settled_on,
        "amount": settlement.amount,
        "method": settlement.method,
        "reference": settlement.reference,
        "allocations": [
            {"invoice": a.invoice.number, "amount": a.amount} for a in allocations
        ],
        "allocated": settlement.allocated,
        "unallocated": settlement.unallocated,
    }
