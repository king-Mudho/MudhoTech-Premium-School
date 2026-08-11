"""Receipts from customers and payments to suppliers."""

from datetime import date
from decimal import Decimal

import pytest

from apps.partners.models import InvoiceStatus
from apps.partners.services import invoicing_service, settlement_service
from apps.partners.services.invoicing_service import PartnerError

pytestmark = pytest.mark.django_db


def test_a_receipt_settles_a_sales_invoice(customer, sales_invoice):
    settlement = settlement_service.settle(
        partner=customer,
        kind="receipt",
        amount=Decimal("900"),
        settled_on=date(2026, 3, 10),
        allocations=[{"invoice": sales_invoice.pk, "amount": Decimal("900")}],
    )
    sales_invoice.refresh_from_db()
    assert settlement.allocated == Decimal("900.0000")
    assert sales_invoice.status == InvoiceStatus.PAID
    assert sales_invoice.balance == Decimal("0.0000")


def test_a_partial_receipt_leaves_the_invoice_part_paid(customer, sales_invoice):
    settlement_service.settle(
        partner=customer, kind="receipt", amount=Decimal("400"),
        settled_on=date(2026, 3, 10),
        allocations=[{"invoice": sales_invoice.pk, "amount": Decimal("400")}],
    )
    sales_invoice.refresh_from_db()
    assert sales_invoice.status == InvoiceStatus.PART_PAID
    assert sales_invoice.balance == Decimal("500.0000")


def test_settlement_numbers_come_from_a_sequence(customer):
    """
    BR-PTR-010. Legacy did `num_rows() + 1` — delete a row and the next receipt
    number collides with an existing one.
    """
    numbers = {
        settlement_service.settle(
            partner=customer, kind="receipt", amount=Decimal("10"),
            settled_on=date(2026, 3, 10),
        ).number
        for _ in range(3)
    }
    assert len(numbers) == 3
    assert all(n.startswith("CRC") for n in numbers)


def test_unallocated_money_is_a_credit_on_account(customer, sales_invoice):
    """
    Something legacy could not represent — a receipt went straight into a
    statement row and had to belong to exactly one invoice.
    """
    settlement = settlement_service.settle(
        partner=customer, kind="receipt", amount=Decimal("1500"),
        settled_on=date(2026, 3, 10),
        allocations=[{"invoice": sales_invoice.pk, "amount": Decimal("900")}],
    )
    assert settlement.unallocated == Decimal("600.0000")


def test_an_allocation_cannot_exceed_the_settlement(customer, sales_invoice):
    settlement = settlement_service.settle(
        partner=customer, kind="receipt", amount=Decimal("100"),
        settled_on=date(2026, 3, 10),
    )
    with pytest.raises(PartnerError) as exc:
        settlement_service.allocate(
            settlement=settlement, invoice_id=sales_invoice.pk, amount=Decimal("500")
        )
    assert exc.value.code == "exceeds_settlement"


def test_an_allocation_cannot_exceed_the_invoice_balance(customer, sales_invoice):
    settlement = settlement_service.settle(
        partner=customer, kind="receipt", amount=Decimal("5000"),
        settled_on=date(2026, 3, 10),
    )
    with pytest.raises(PartnerError) as exc:
        settlement_service.allocate(
            settlement=settlement, invoice_id=sales_invoice.pk, amount=Decimal("2000")
        )
    assert exc.value.code == "exceeds_invoice_balance"


def test_a_receipt_cannot_settle_a_purchase_invoice(both, chart, period):
    """
    Crossing the two would net a sale against a purchase. Legacy kept them in
    separate tables, so the question could not arise — and neither could the
    combined statement.
    """
    purchase = invoicing_service.create_invoice(
        partner=both, kind="purchase", invoice_date=date(2026, 3, 1),
        lines=[{"description": "Bought", "quantity": 1, "unit_price": 200}],
    )
    settlement = settlement_service.settle(
        partner=both, kind="receipt", amount=Decimal("200"),
        settled_on=date(2026, 3, 10),
    )
    with pytest.raises(PartnerError) as exc:
        settlement_service.allocate(
            settlement=settlement, invoice_id=purchase.pk, amount=Decimal("200")
        )
    assert exc.value.code == "wrong_invoice_kind"


def test_money_cannot_be_allocated_to_another_partners_invoice(
    customer, supplier, sales_invoice
):
    settlement = settlement_service.settle(
        partner=supplier, kind="payment", amount=Decimal("100"),
        settled_on=date(2026, 3, 10),
    )
    with pytest.raises(PartnerError) as exc:
        settlement_service.allocate(
            settlement=settlement, invoice_id=sales_invoice.pk, amount=Decimal("100")
        )
    assert exc.value.code == "partner_mismatch"


def test_money_cannot_be_allocated_to_a_draft(customer, chart, period):
    invoice = invoicing_service.create_invoice(
        partner=customer, kind="sales", invoice_date=date(2026, 3, 1),
        lines=[{"description": "X", "quantity": 1, "unit_price": 100}],
        issue=False,
    )
    settlement = settlement_service.settle(
        partner=customer, kind="receipt", amount=Decimal("100"),
        settled_on=date(2026, 3, 10),
    )
    with pytest.raises(PartnerError) as exc:
        settlement_service.allocate(
            settlement=settlement, invoice_id=invoice.pk, amount=Decimal("100")
        )
    assert exc.value.code == "invoice_is_draft"


def test_auto_allocation_settles_oldest_first(customer, chart, period):
    older = invoicing_service.create_invoice(
        partner=customer, kind="sales", invoice_date=date(2026, 1, 1),
        lines=[{"description": "Jan", "quantity": 1, "unit_price": 300}],
    )
    newer = invoicing_service.create_invoice(
        partner=customer, kind="sales", invoice_date=date(2026, 2, 1),
        lines=[{"description": "Feb", "quantity": 1, "unit_price": 300}],
    )
    settlement = settlement_service.settle(
        partner=customer, kind="receipt", amount=Decimal("400"),
        settled_on=date(2026, 3, 10),
    )
    settlement_service.auto_allocate(settlement=settlement)

    older.refresh_from_db()
    newer.refresh_from_db()
    assert older.balance == Decimal("0.0000")
    assert newer.balance == Decimal("200.0000")


def test_reversing_an_allocation_returns_the_credit(customer, sales_invoice):
    settlement = settlement_service.settle(
        partner=customer, kind="receipt", amount=Decimal("900"),
        settled_on=date(2026, 3, 10),
        allocations=[{"invoice": sales_invoice.pk, "amount": Decimal("900")}],
    )
    settlement_service.reverse_allocation(
        settlement=settlement, invoice_id=sales_invoice.pk
    )
    sales_invoice.refresh_from_db()
    settlement.refresh_from_db()
    assert sales_invoice.balance == Decimal("900.0000")
    assert settlement.unallocated == Decimal("900.0000")


# ---------------------------------------------------------------- the ledger


def test_a_receipt_debits_cash_and_credits_receivable(customer, sales_invoice, chart):
    settlement = settlement_service.settle(
        partner=customer, kind="receipt", amount=Decimal("900"),
        settled_on=date(2026, 3, 10), method="cash",
        allocations=[{"invoice": sales_invoice.pk, "amount": Decimal("900")}],
    )
    entry = settlement.journal_entry
    assert entry.is_balanced
    assert entry.lines.get(account=chart["1000"]).debit == Decimal("900.0000")
    assert entry.lines.get(account=chart["1250"]).credit == Decimal("900.0000")


def test_a_supplier_payment_debits_payable_and_credits_bank(
    supplier, purchase_invoice, chart
):
    settlement = settlement_service.settle(
        partner=supplier, kind="payment", amount=Decimal("1000"),
        settled_on=date(2026, 3, 10),
        allocations=[{"invoice": purchase_invoice.pk, "amount": Decimal("1000")}],
    )
    entry = settlement.journal_entry
    assert entry.lines.get(account=chart["2000"]).debit == Decimal("1000.0000")
    assert entry.lines.get(account=chart["1100"]).credit == Decimal("1000.0000")


def test_the_control_accounts_clear_when_everything_settles(
    customer, sales_invoice, chart
):
    """
    Invoice then receipt should leave trade receivable at zero — the check
    legacy could not perform, since neither side posted.
    """
    from apps.finance.services import ledger_service

    settlement_service.settle(
        partner=customer, kind="receipt", amount=Decimal("900"),
        settled_on=date(2026, 3, 10),
        allocations=[{"invoice": sales_invoice.pk, "amount": Decimal("900")}],
    )
    assert ledger_service.account_balance(chart["1250"])["balance"] == Decimal("0.0000")
    assert ledger_service.trial_balance()["balanced"]


# -------------------------------------------------------------- the statement


def test_a_statement_covers_both_directions(both, chart, period):
    """
    ★ The combined statement legacy could not produce, because a party that both
    bought and sold existed as two unrelated records in two tables.
    """
    invoicing_service.create_invoice(
        partner=both, kind="sales", invoice_date=date(2026, 3, 1),
        lines=[{"description": "Sold to them", "quantity": 1, "unit_price": 500}],
    )
    invoicing_service.create_invoice(
        partner=both, kind="purchase", invoice_date=date(2026, 3, 5),
        lines=[{"description": "Bought from them", "quantity": 1, "unit_price": 200}],
    )

    statement = invoicing_service.statement(partner=both)
    assert len(statement["rows"]) == 2
    # They owe us 500, we owe them 200 — net 300 in our favour.
    assert statement["closing_balance"] == Decimal("300.0000")


def test_a_statement_runs_a_balance(customer, sales_invoice):
    settlement_service.settle(
        partner=customer, kind="receipt", amount=Decimal("400"),
        settled_on=date(2026, 3, 10),
        allocations=[{"invoice": sales_invoice.pk, "amount": Decimal("400")}],
    )
    statement = invoicing_service.statement(partner=customer)
    assert [row["balance"] for row in statement["rows"]] == [
        Decimal("900.0000"),
        Decimal("500.0000"),
    ]


# ------------------------------------------------------------------- ageing


def test_outstanding_ages_by_due_date(customer, chart, period):
    """Legacy had no ageing, and no due date to age against."""
    invoicing_service.create_invoice(
        partner=customer, kind="sales", invoice_date=date(2026, 1, 1),
        due_date=date(2026, 1, 31),
        lines=[{"description": "Old", "quantity": 1, "unit_price": 100}],
    )
    result = invoicing_service.outstanding(as_of=date(2026, 3, 15))
    row = result["rows"][0]
    assert row["days_overdue"] == 43
    assert row["bucket"] == "31-60"
    assert result["total"] == Decimal("100.0000")


def test_outstanding_excludes_settled_invoices(customer, sales_invoice):
    settlement_service.settle(
        partner=customer, kind="receipt", amount=Decimal("900"),
        settled_on=date(2026, 3, 10),
        allocations=[{"invoice": sales_invoice.pk, "amount": Decimal("900")}],
    )
    result = invoicing_service.outstanding(as_of=date(2026, 4, 1))
    assert result["rows"] == []


def test_outstanding_can_be_filtered_by_direction(
    customer, supplier, sales_invoice, purchase_invoice
):
    payables = invoicing_service.outstanding(kind="purchase", as_of=date(2026, 4, 1))
    assert len(payables["rows"]) == 1
    assert payables["rows"][0]["partner"] == "Moyo Stationers"
