"""
Functional parity — Customer / Supplier.

Legacy kept four tables where two would do, wrote the same calculation twice and
got it wrong both times in opposite directions, and posted nothing to the
ledger. Every test here asserts a recorded departure.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.partners.models import (
    Partner,
    PartnerInvoice,
    PartnerInvoiceLine,
    PartnerSettlement,
)
from apps.partners.services import invoicing_service

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------ ★ the money


def test_parity_the_customer_invoice_no_longer_ignores_quantity():
    """
    ★ **Deprecate** MKS. `Customer::customer_invoice()`:

        $total_discount = $price * ($discount / 100);
        $total_amount   = $price - $total_discount;

    `quantity` is collected from the form, stored in the row, and **never
    multiplied**. Ten units at 100 each invoiced as 100 — the school under-billed
    its customers by a factor of the quantity.
    """
    result = invoicing_service.compute_line(
        quantity=Decimal("10"), unit_price=Decimal("100")
    )
    assert result["line_total"] == Decimal("1000.0000")
    assert result["line_total"] != Decimal("100.0000"), "the legacy answer"


def test_parity_the_supplier_discount_applies_to_the_line():
    """
    ★ **Deprecate** MKS. `Supplier::supplier_invoice()`:

        $total_discount = ($price)*($discount/100);
        $total_amount = ($quantity*$price) - $total_discount;

    The discount comes off **one unit**, not the line. Ten units at 100 with 10%
    off came to 990 rather than 900 — the school overstated what it owed its
    suppliers by the discount on nine units.
    """
    result = invoicing_service.compute_line(
        quantity=Decimal("10"),
        unit_price=Decimal("100"),
        discount_percent=Decimal("10"),
    )
    assert result["line_total"] == Decimal("900.0000")
    assert result["line_total"] != Decimal("990.0000"), "the legacy answer"


def test_parity_both_directions_use_one_calculation(customer, supplier):
    """
    ★ The root cause: legacy had the calculation written twice, in two
    controllers, and the two copies drifted into different bugs. One function
    now serves both, so they cannot disagree.
    """
    lines = [
        {
            "description": "Item",
            "quantity": Decimal("10"),
            "unit_price": Decimal("100"),
            "discount_percent": Decimal("10"),
        }
    ]
    sale = invoicing_service.create_invoice(
        partner=customer, kind="sales", invoice_date=date(2026, 3, 1), lines=lines
    )
    purchase = invoicing_service.create_invoice(
        partner=supplier, kind="purchase", invoice_date=date(2026, 3, 1), lines=lines
    )
    assert sale.total == purchase.total == Decimal("900.0000")


def test_parity_the_line_arithmetic_is_enforced_by_the_database(sales_invoice):
    """
    A check constraint, not a convention: `line_total = gross − discount_amount`.
    Legacy stored a total that agreed with neither of its own inputs.
    """
    from django.db import IntegrityError, transaction

    line = sales_invoice.lines.first()
    with pytest.raises(IntegrityError), transaction.atomic():
        PartnerInvoiceLine.objects.filter(pk=line.pk).update(
            line_total=Decimal("12345.0000")
        )


# ------------------------------------------------------------------- types


def test_parity_trade_money_is_decimal_not_varchar():
    """
    **Deprecate** MKS (BR-FIN-003). `customer_invoice.quantity`, `.price`,
    `.discount` and `.total_amount` are all `varchar(100)`, as are the supplier
    equivalents.
    """
    for field_name in ("subtotal", "discount_total", "total", "amount_paid"):
        field = PartnerInvoice._meta.get_field(field_name)
        assert field.get_internal_type() == "DecimalField"
        assert (field.max_digits, field.decimal_places) == (18, 4)

    assert PartnerInvoiceLine._meta.get_field("quantity").get_internal_type() == (
        "DecimalField"
    )


def test_parity_invoice_dates_are_real_dates():
    """**Deprecate** MKS. `inv_date varchar(30)`, `date_created varchar(30)`."""
    for field_name in ("invoice_date", "due_date"):
        assert PartnerInvoice._meta.get_field(field_name).get_internal_type() == (
            "DateField"
        )


def test_parity_a_partner_is_a_foreign_key_not_a_name_string(sales_invoice):
    """
    **Deprecate** MKS. `customer_invoice.name varchar(200)` held the customer's
    **name**. Renaming a customer detached its invoice history, and two
    customers with the same name shared one.
    """
    assert PartnerInvoice._meta.get_field("partner").many_to_one
    assert sales_invoice.partner_id is not None


def test_parity_the_gl_account_is_a_foreign_key(sales_invoice):
    """**Deprecate** MKS. `gl_account varchar(100)` — an account *name*."""
    assert PartnerInvoice._meta.get_field("account").many_to_one


# -------------------------------------------------------------- the header


def test_parity_an_invoice_has_one_header_for_many_lines(customer):
    """
    ★ **Deprecate** MKS. `customer_invoice` and `supplier_invoice` have no
    header: each row *is* a line, repeating `inv_date`, `inv_number`, `name` and
    `currency`, with nothing keeping the copies consistent. Two rows could share
    a number while disagreeing about the date or the customer.
    """
    invoice = invoicing_service.create_invoice(
        partner=customer,
        kind="sales",
        invoice_date=date(2026, 3, 1),
        lines=[
            {"description": "A", "quantity": 1, "unit_price": 10},
            {"description": "B", "quantity": 2, "unit_price": 20},
            {"description": "C", "quantity": 3, "unit_price": 30},
        ],
    )
    assert invoice.lines.count() == 3
    assert PartnerInvoice.objects.filter(number=invoice.number).count() == 1
    # One date, one partner, one currency — for all three lines.
    assert {line.invoice_id for line in invoice.lines.all()} == {invoice.pk}


def test_parity_one_party_needs_only_one_record(both):
    """
    **Deprecate** MKS. `customer` and `supplier` are two tables with **identical
    columns**, so a party that both bought and sold existed twice with nothing
    linking the records — and its statement was split in half.
    """
    assert both.is_customer and both.is_supplier
    assert Partner.objects.filter(name=both.name).count() == 1


def test_parity_a_statement_covers_both_directions(both, chart, period):
    invoicing_service.create_invoice(
        partner=both, kind="sales", invoice_date=date(2026, 3, 1),
        lines=[{"description": "Sold", "quantity": 1, "unit_price": 500}],
    )
    invoicing_service.create_invoice(
        partner=both, kind="purchase", invoice_date=date(2026, 3, 5),
        lines=[{"description": "Bought", "quantity": 1, "unit_price": 200}],
    )
    statement = invoicing_service.statement(partner=both)
    assert len(statement["rows"]) == 2
    assert statement["closing_balance"] == Decimal("300.0000")


# ------------------------------------------------------------------ numbers


def test_parity_invoice_numbers_do_not_come_from_a_row_count(customer):
    """
    **Deprecate** MKS. `$countStmt = $this->db->count_all('customer_statement');
    $seqStmt = $countStmt + 1;` — a COUNT, of a **different table**, so deleting
    any statement row made the next invoice number collide with an existing
    invoice.
    """
    invoices = [
        invoicing_service.create_invoice(
            partner=customer, kind="sales", invoice_date=date(2026, 3, 1),
            lines=[{"description": "X", "quantity": 1, "unit_price": 10}],
        )
        for _ in range(3)
    ]
    numbers = [i.number for i in invoices]
    assert len(set(numbers)) == 3

    # Delete the middle one; the next number must not reuse anything.
    invoices[1].delete()
    nxt = invoicing_service.create_invoice(
        partner=customer, kind="sales", invoice_date=date(2026, 3, 1),
        lines=[{"description": "X", "quantity": 1, "unit_price": 10}],
    )
    assert nxt.number not in numbers


def test_parity_sales_and_purchase_numbers_are_separate(customer, supplier):
    """
    **Improve** on MKS, which used one `inv_number` field for both — so a
    supplier's own invoice number could collide with one the school had issued.
    """
    sale = invoicing_service.create_invoice(
        partner=customer, kind="sales", invoice_date=date(2026, 3, 1),
        lines=[{"description": "X", "quantity": 1, "unit_price": 10}],
    )
    purchase = invoicing_service.create_invoice(
        partner=supplier, kind="purchase", invoice_date=date(2026, 3, 1),
        lines=[{"description": "Y", "quantity": 1, "unit_price": 10}],
    )
    assert sale.number != purchase.number
    assert sale.number.startswith("SIN") and purchase.number.startswith("PIN")


def test_parity_a_suppliers_own_reference_has_its_own_field(supplier, chart, period):
    invoice = invoicing_service.create_invoice(
        partner=supplier, kind="purchase", invoice_date=date(2026, 3, 1),
        partner_reference="MOYO-4471",
        lines=[{"description": "Y", "quantity": 1, "unit_price": 10}],
    )
    assert invoice.number.startswith("PIN")
    assert invoice.partner_reference == "MOYO-4471"


# ---------------------------------------------------------------- no temp table


def test_parity_drafts_are_not_held_in_a_shared_table(customer, chart, period):
    """
    **Deprecate** MKS. In-progress supplier invoices lived in `tempsup_invoice`
    — a global table with **no owning-user column** — and `delete_temp()` ran
    `$this->db->empty_table('tempsup_invoice')`, wiping every user's work.

    A draft here is a real invoice with its own identity.
    """
    mine = invoicing_service.create_invoice(
        partner=customer, kind="sales", invoice_date=date(2026, 3, 1),
        lines=[{"description": "Mine", "quantity": 1, "unit_price": 10}],
        issue=False,
    )
    theirs = invoicing_service.create_invoice(
        partner=customer, kind="sales", invoice_date=date(2026, 3, 1),
        lines=[{"description": "Theirs", "quantity": 1, "unit_price": 20}],
        issue=False,
    )
    mine.delete()
    assert PartnerInvoice.objects.filter(pk=theirs.pk).exists()


# ------------------------------------------------------------------- ledger


def test_parity_trade_invoices_post_to_the_ledger(sales_invoice, purchase_invoice, chart):
    """
    ★ **Improve** on MKS. `gl_account` was an account name on the row and no code
    ever acted on it — nothing was posted, in either direction.
    """
    from apps.finance.services import ledger_service

    assert sales_invoice.journal_entry is not None
    assert purchase_invoice.journal_entry is not None
    assert ledger_service.account_balance(chart["1250"])["balance"] == Decimal("900.0000")
    assert ledger_service.account_balance(chart["2000"])["balance"] == Decimal("1000.0000")
    assert ledger_service.trial_balance()["balanced"]


def test_parity_settlements_are_rows_not_statement_entries(customer, sales_invoice):
    """
    **Improve** on MKS, where a receipt was written straight into a statement
    table and therefore had to belong to exactly one invoice — there was no way
    to hold money on account or spread it.
    """
    from apps.partners.services import settlement_service

    settlement = settlement_service.settle(
        partner=customer, kind="receipt", amount=Decimal("1500"),
        settled_on=date(2026, 3, 10),
        allocations=[{"invoice": sales_invoice.pk, "amount": Decimal("900")}],
    )
    assert PartnerSettlement.objects.filter(pk=settlement.pk).exists()
    assert settlement.unallocated == Decimal("600.0000")


# -------------------------------------------------------------- permissions


def test_parity_partners_have_their_own_permissions(seeded):
    """
    **Deprecate** MKS. `Customer.php` and `Supplier.php` gate every method on
    `hasPrivilege('class', …)` — the Academics class permission — and both
    `Customer::edit()` and `Supplier::edit()` have **no gate at all**. The write
    paths are gated on `can_view`, so anyone who could read could invoice.
    """
    from apps.accounts.models import PermissionModule, Role

    for code in (
        "partners.customer",
        "partners.supplier",
        "partners.invoice",
        "partners.settlement",
        "partners.report",
    ):
        assert PermissionModule.objects.filter(code=code, is_active=True).exists()

    teacher = Role.objects.get(code="teacher")
    assert not teacher.permissions.filter(module__code__startswith="partners.").exists()

    accountant = Role.objects.get(code="accountant")
    assert accountant.permissions.filter(
        module__code="partners.invoice", can_approve=True
    ).exists()


# ----------------------------------------------------- not carried forward


def test_parity_stock_is_not_moved_by_the_gl_account_field():
    """
    A finding, recorded rather than reproduced.

    `Supplier::supplier_invoice()` does:

        $itemcode = $this->input->post('account_name');  // the GL ACCOUNT field
        $this->uniformitem_model->update_uniformitem_quantity($itemcode, $qty);

    It increments uniform stock using the **GL account name** as the item code.
    Trade invoicing here does not touch stock; that belongs to Inventory
    (module 15), keyed on a real item.
    """
    field_names = {f.name for f in PartnerInvoiceLine._meta.get_fields()}
    for legacy_field in ("warehouse", "originalqnty", "mv_expense"):
        assert legacy_field not in field_names
