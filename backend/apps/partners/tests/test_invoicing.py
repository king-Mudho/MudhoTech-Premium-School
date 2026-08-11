"""
Trade invoicing.

The arithmetic tests come first, because that is where legacy lost money — in
two different directions, from two copies of the same calculation.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.partners.models import InvoiceStatus, PartnerInvoice
from apps.partners.services import invoicing_service, partner_service
from apps.partners.services.invoicing_service import PartnerError

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------- the arithmetic


def test_a_line_total_multiplies_quantity_by_price():
    """
    ★ `Customer::customer_invoice()` did `$total_amount = $price - discount` —
    quantity was collected, stored, and never multiplied. Ten units at 100
    invoiced as 100.
    """
    result = invoicing_service.compute_line(
        quantity=Decimal("10"), unit_price=Decimal("100")
    )
    assert result["gross"] == Decimal("1000.0000")
    assert result["line_total"] == Decimal("1000.0000")


def test_a_discount_applies_to_the_line_not_the_unit_price():
    """
    ★ `Supplier::supplier_invoice()` did
    `($quantity*$price) - ($price * $discount/100)` — the discount came off one
    unit, so 10 × 100 less 10% came to 990 instead of 900.
    """
    result = invoicing_service.compute_line(
        quantity=Decimal("10"),
        unit_price=Decimal("100"),
        discount_percent=Decimal("10"),
    )
    assert result["gross"] == Decimal("1000.0000")
    assert result["discount_amount"] == Decimal("100.0000")
    assert result["line_total"] == Decimal("900.0000")
    assert result["line_total"] != Decimal("990.0000"), "the legacy supplier answer"
    assert result["line_total"] != Decimal("90.0000"), "the legacy customer answer"


def test_the_same_arithmetic_serves_both_directions(customer, supplier):
    """
    Legacy wrote the calculation twice and the two copies drifted. One function
    now serves both, so they cannot disagree.
    """
    lines = [
        {
            "description": "Item",
            "quantity": Decimal("7"),
            "unit_price": Decimal("31.50"),
            "discount_percent": Decimal("12.5"),
        }
    ]
    sale = invoicing_service.create_invoice(
        partner=customer, kind="sales", invoice_date=date(2026, 3, 1), lines=lines
    )
    purchase = invoicing_service.create_invoice(
        partner=supplier, kind="purchase", invoice_date=date(2026, 3, 1), lines=lines
    )
    assert sale.total == purchase.total == Decimal("192.9375")


def test_a_zero_discount_leaves_the_line_whole():
    result = invoicing_service.compute_line(
        quantity=Decimal("3"), unit_price=Decimal("25")
    )
    assert result["line_total"] == Decimal("75.0000")
    assert result["discount_amount"] == Decimal("0.0000")


def test_a_full_discount_leaves_nothing():
    result = invoicing_service.compute_line(
        quantity=Decimal("3"), unit_price=Decimal("25"), discount_percent=Decimal("100")
    )
    assert result["line_total"] == Decimal("0.0000")


def test_a_discount_above_a_hundred_percent_is_refused():
    """BR-PTR-005 — legacy had no bound, so a 200% discount went negative."""
    with pytest.raises(PartnerError) as exc:
        invoicing_service.compute_line(
            quantity=Decimal("1"), unit_price=Decimal("10"), discount_percent=Decimal("200")
        )
    assert exc.value.code == "discount_out_of_range"


def test_a_zero_quantity_is_refused():
    with pytest.raises(PartnerError) as exc:
        invoicing_service.compute_line(quantity=Decimal("0"), unit_price=Decimal("10"))
    assert exc.value.code == "quantity_not_positive"


def test_fractional_quantities_work():
    """Hours, kilograms, metres — legacy's varchar quantity coerced oddly."""
    result = invoicing_service.compute_line(
        quantity=Decimal("2.5"), unit_price=Decimal("40")
    )
    assert result["line_total"] == Decimal("100.0000")


# ----------------------------------------------------------------- the header


def test_an_invoice_has_a_header_and_lines(sales_invoice):
    """
    BR-PTR-002. Legacy had no header: each row repeated `inv_date`,
    `inv_number`, `name` and `currency`, with nothing keeping the copies
    consistent.
    """
    assert sales_invoice.lines.count() == 1
    assert sales_invoice.total == Decimal("900.0000")
    assert sales_invoice.subtotal == Decimal("1000.0000")
    assert sales_invoice.discount_total == Decimal("100.0000")


def test_totals_come_from_the_lines(customer):
    invoice = invoicing_service.create_invoice(
        partner=customer,
        kind="sales",
        invoice_date=date(2026, 3, 1),
        lines=[
            {"description": "A", "quantity": Decimal("2"), "unit_price": Decimal("50")},
            {"description": "B", "quantity": Decimal("1"), "unit_price": Decimal("30")},
            {
                "description": "C",
                "quantity": Decimal("4"),
                "unit_price": Decimal("25"),
                "discount_percent": Decimal("50"),
            },
        ],
    )
    assert invoice.subtotal == Decimal("230.0000")
    assert invoice.discount_total == Decimal("50.0000")
    assert invoice.total == Decimal("180.0000")


def test_invoice_numbers_come_from_a_sequence(customer):
    """
    BR-PTR-003. Legacy did `count_all('customer_statement') + 1` — a COUNT, of a
    *different table*, so deleting a statement row made the next invoice number
    collide with an existing invoice.
    """
    numbers = {
        invoicing_service.create_invoice(
            partner=customer,
            kind="sales",
            invoice_date=date(2026, 3, 1),
            lines=[{"description": "X", "quantity": 1, "unit_price": 10}],
        ).number
        for _ in range(3)
    }
    assert len(numbers) == 3
    assert all(n.startswith("SIN") for n in numbers)


def test_sales_and_purchase_numbers_do_not_collide(customer, supplier):
    """
    Legacy used one `inv_number` field for both, so an incoming supplier invoice
    number could collide with one the school had issued.
    """
    sale = invoicing_service.create_invoice(
        partner=customer, kind="sales", invoice_date=date(2026, 3, 1),
        lines=[{"description": "X", "quantity": 1, "unit_price": 10}],
    )
    purchase = invoicing_service.create_invoice(
        partner=supplier, kind="purchase", invoice_date=date(2026, 3, 1),
        lines=[{"description": "Y", "quantity": 1, "unit_price": 10}],
    )
    assert sale.number.startswith("SIN") and purchase.number.startswith("PIN")


def test_a_due_date_comes_from_the_partners_terms(customer, supplier):
    """Legacy had no due date at all — an invoice was raised and never fell due."""
    sale = invoicing_service.create_invoice(
        partner=customer, kind="sales", invoice_date=date(2026, 3, 1),
        lines=[{"description": "X", "quantity": 1, "unit_price": 10}],
    )
    purchase = invoicing_service.create_invoice(
        partner=supplier, kind="purchase", invoice_date=date(2026, 3, 1),
        lines=[{"description": "Y", "quantity": 1, "unit_price": 10}],
    )
    assert sale.due_date == date(2026, 3, 31)   # 30-day terms
    assert purchase.due_date == date(2026, 3, 15)  # 14-day terms


def test_a_due_date_before_the_invoice_date_is_refused(customer):
    with pytest.raises(PartnerError) as exc:
        invoicing_service.create_invoice(
            partner=customer, kind="sales", invoice_date=date(2026, 3, 1),
            due_date=date(2026, 2, 1),
            lines=[{"description": "X", "quantity": 1, "unit_price": 10}],
        )
    assert exc.value.code == "due_before_issue"


def test_an_invoice_needs_at_least_one_line(customer):
    with pytest.raises(PartnerError) as exc:
        invoicing_service.create_invoice(
            partner=customer, kind="sales", invoice_date=date(2026, 3, 1), lines=[]
        )
    assert exc.value.code == "no_lines"


# ------------------------------------------------------------------- the role


def test_a_supplier_cannot_be_sent_a_sales_invoice(supplier):
    with pytest.raises(PartnerError) as exc:
        invoicing_service.create_invoice(
            partner=supplier, kind="sales", invoice_date=date(2026, 3, 1),
            lines=[{"description": "X", "quantity": 1, "unit_price": 10}],
        )
    assert exc.value.code == "not_a_customer"


def test_one_party_can_be_both_customer_and_supplier(both):
    """
    BR-PTR-021. Legacy needed two records in two tables for this, so the party's
    statement was split in half with nothing linking the halves.
    """
    sale = invoicing_service.create_invoice(
        partner=both, kind="sales", invoice_date=date(2026, 3, 1),
        lines=[{"description": "Sold", "quantity": 1, "unit_price": 500}],
    )
    purchase = invoicing_service.create_invoice(
        partner=both, kind="purchase", invoice_date=date(2026, 3, 5),
        lines=[{"description": "Bought", "quantity": 1, "unit_price": 200}],
    )
    assert sale.partner_id == purchase.partner_id


def test_an_inactive_partner_cannot_be_invoiced(customer):
    partner_service.deactivate(partner=customer)
    customer.refresh_from_db()
    with pytest.raises(PartnerError) as exc:
        invoicing_service.create_invoice(
            partner=customer, kind="sales", invoice_date=date(2026, 3, 1),
            lines=[{"description": "X", "quantity": 1, "unit_price": 10}],
        )
    assert exc.value.code == "partner_inactive"


# ------------------------------------------------------------------- drafts


def test_a_draft_can_have_lines_added_and_removed(customer):
    invoice = invoicing_service.create_invoice(
        partner=customer, kind="sales", invoice_date=date(2026, 3, 1),
        lines=[{"description": "First", "quantity": 1, "unit_price": 100}],
        issue=False,
    )
    assert invoice.status == InvoiceStatus.DRAFT

    line = invoicing_service.add_line(
        invoice=invoice, description="Second", quantity=2, unit_price=50
    )
    invoice.refresh_from_db()
    assert invoice.total == Decimal("200.0000")

    invoicing_service.remove_line(invoice=invoice, line_id=line.pk)
    invoice.refresh_from_db()
    assert invoice.total == Decimal("100.0000")


def test_an_issued_invoice_cannot_have_its_lines_changed(sales_invoice):
    """
    BR-PTR-006. Legacy allowed any row to be edited at any time — and since a
    "row" was a line carrying its own copy of the header, editing one line could
    change the invoice's date or customer for that line alone.
    """
    with pytest.raises(PartnerError) as exc:
        invoicing_service.add_line(
            invoice=sales_invoice, description="Sneaky", quantity=1, unit_price=1
        )
    assert exc.value.code == "invoice_not_draft"


def test_a_draft_does_not_post_to_the_ledger(customer, chart):
    invoice = invoicing_service.create_invoice(
        partner=customer, kind="sales", invoice_date=date(2026, 3, 1),
        lines=[{"description": "X", "quantity": 1, "unit_price": 100}],
        issue=False,
    )
    assert invoice.journal_entry_id is None


def test_issuing_a_draft_posts_it(customer, chart, period):
    invoice = invoicing_service.create_invoice(
        partner=customer, kind="sales", invoice_date=date(2026, 3, 1),
        lines=[{"description": "X", "quantity": 1, "unit_price": 100}],
        issue=False,
    )
    issued = invoicing_service.issue_invoice(invoice=invoice)
    assert issued.status == InvoiceStatus.ISSUED
    assert issued.journal_entry is not None


# ---------------------------------------------------------------- the ledger


def test_a_sales_invoice_debits_receivable_and_credits_income(sales_invoice, chart):
    """Legacy posted nothing — `gl_account` was an account name on the row."""
    entry = sales_invoice.journal_entry
    assert entry.is_balanced
    assert entry.lines.get(account=chart["1250"]).debit == Decimal("900.0000")
    assert entry.lines.get(account=chart["4300"]).credit == Decimal("900.0000")


def test_a_purchase_invoice_debits_expense_and_credits_payable(
    purchase_invoice, chart
):
    entry = purchase_invoice.journal_entry
    assert entry.is_balanced
    assert entry.lines.get(account=chart["5600"]).debit == Decimal("1000.0000")
    assert entry.lines.get(account=chart["2000"]).credit == Decimal("1000.0000")


def test_the_ledger_balances_after_trade_activity(sales_invoice, purchase_invoice):
    from apps.finance.services import ledger_service

    assert ledger_service.trial_balance()["balanced"]


# ------------------------------------------------------------- cancellation


def test_cancelling_reverses_the_posting(sales_invoice, chart):
    from apps.finance.services import ledger_service

    invoicing_service.cancel_invoice(invoice=sales_invoice)
    sales_invoice.refresh_from_db()
    assert sales_invoice.status == InvoiceStatus.CANCELLED
    assert ledger_service.account_balance(chart["1250"])["balance"] == Decimal("0.0000")
    assert ledger_service.trial_balance()["balanced"]


def test_an_invoice_with_payments_cannot_be_cancelled(sales_invoice, customer):
    from apps.partners.services import settlement_service

    settlement_service.settle(
        partner=customer, kind="receipt", amount=Decimal("100"),
        settled_on=date(2026, 3, 10),
        allocations=[{"invoice": sales_invoice.pk, "amount": Decimal("100")}],
    )
    sales_invoice.refresh_from_db()
    with pytest.raises(PartnerError) as exc:
        invoicing_service.cancel_invoice(invoice=sales_invoice)
    assert exc.value.code == "invoice_has_payments"


def test_an_invoice_is_soft_deleted_not_destroyed(sales_invoice):
    sales_invoice.delete()
    assert not PartnerInvoice.objects.filter(pk=sales_invoice.pk).exists()
    assert PartnerInvoice.all_objects.filter(pk=sales_invoice.pk).exists()
