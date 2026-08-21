"""
Functional parity — Inventory.

Two defining defects: an `is_returned` flag inverted at both ends, and a stock
movement whose direction was a plus-or-minus character.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.inventory.models import Item, ItemIssue, StockMovement
from apps.inventory.services import stock_service

pytestmark = pytest.mark.django_db


# ------------------------------------------------------- ★ the inverted flag


def test_parity_there_is_no_inverted_return_flag(
    stocked_projector, main_store, teacher
):
    """
    ★ **Deprecate** MKS.

    `item_issue.is_returned int(2) NOT NULL DEFAULT '1'` and `Issueitem::add()`
    never sets it, so **every issue was born flagged as returned**. Then
    `Issueitem::returnItem()` set it to **0** — the value meaning *not*
    returned. The flag was inverted in both directions and nothing could say
    what was actually out.

    Here there is no flag: what is still out is `quantity - returned_quantity`.
    """
    field_names = {f.name for f in ItemIssue._meta.get_fields()}
    assert "is_returned" not in field_names

    issue = stock_service.issue_item(
        item=stocked_projector, store=main_store, issued_to=teacher, quantity=1
    )
    assert issue.is_outstanding, "an issue starts outstanding, not returned"

    stock_service.return_item(issue=issue)
    issue.refresh_from_db()
    assert not issue.is_outstanding, "and returning it makes it not outstanding"


def test_parity_outstanding_is_answerable(
    stocked_chalk, stocked_projector, main_store, teacher
):
    """The report legacy's inverted flag made impossible."""
    stock_service.issue_item(
        item=stocked_projector, store=main_store, issued_to=teacher, quantity=1
    )
    closed = stock_service.issue_item(
        item=stocked_chalk, store=main_store, issued_to=teacher, quantity=5
    )
    stock_service.return_item(issue=closed)

    report = stock_service.outstanding_issues()
    assert report["total_outstanding"] == 1


# ------------------------------------------------------ ★ the direction


def test_parity_a_movement_direction_is_not_a_character(stocked_chalk, main_store):
    """
    ★ **Deprecate** MKS. `item_stock.symbol varchar(10) DEFAULT '+'` — the
    *direction* of a stock movement was a plus or minus sign stored as text, so a
    typo silently reversed a movement and stock on hand was only as reliable as
    that one character.
    """
    field_names = {f.name for f in StockMovement._meta.get_fields()}
    assert "symbol" not in field_names

    field = StockMovement._meta.get_field("kind")
    assert field.choices is not None
    # Every kind states its own direction.
    kinds = {c[0] for c in field.choices}
    assert {"receipt", "issue", "return", "adjustment_in", "adjustment_out"} <= kinds


def test_parity_stock_is_derived_from_movements(stocked_chalk, main_store):
    """BR-INV-002 — never a stored figure."""
    assert stock_service.stock_on_hand(stocked_chalk) == 100
    stock_service.record_movement(
        item=stocked_chalk, store=main_store, kind="issue", quantity=40
    )
    assert stock_service.stock_on_hand(stocked_chalk) == 60


def test_parity_stock_cannot_go_negative(stocked_chalk, main_store):
    """
    **Improve** on MKS, which had no such check — `item_stock` could describe
    negative holdings.
    """
    from apps.inventory.services.stock_service import InventoryError

    with pytest.raises(InventoryError) as exc:
        stock_service.record_movement(
            item=stocked_chalk, store=main_store, kind="issue", quantity=101
        )
    assert exc.value.code == "insufficient_stock"


# ---------------------------------------------------------------- the dates


def test_parity_due_and_return_dates_are_separate(
    stocked_projector, main_store, teacher
):
    """
    **Deprecate** MKS. `returnItem()` overwrote `return_date`, which held the
    **due date** from the issue form — the same defect as the library.
    """
    field_names = {f.name for f in ItemIssue._meta.get_fields()}
    assert "due_on" in field_names and "returned_on" in field_names
    assert "return_date" not in field_names

    issue = stock_service.issue_item(
        item=stocked_projector, store=main_store, issued_to=teacher, quantity=1,
        issued_on=date(2026, 3, 5), due_on=date(2026, 3, 12),
    )
    stock_service.return_item(issue=issue, returned_on=date(2026, 3, 20))
    issue.refresh_from_db()
    assert issue.due_on == date(2026, 3, 12)


# ------------------------------------------------------------------- keys


def test_parity_people_are_keys_not_name_strings(stocked_chalk, main_store, teacher):
    """
    **Deprecate** MKS. `item_issue.issue_to`, `.issue_from`, `.received_by` and
    `.issue_by` were all `varchar(100)` name strings.
    """
    assert ItemIssue._meta.get_field("issued_to").many_to_one
    assert ItemIssue._meta.get_field("issued_by").many_to_one
    assert ItemIssue._meta.get_field("received_by").many_to_one


def test_parity_the_supplier_is_the_one_party_register(supplier):
    """
    **Deprecate** MKS. `item_supplier` was a **third** supplier table, after
    `supplier` and the uniform supplier. Module 11 built one party register and
    this module reuses it.
    """
    field = StockMovement._meta.get_field("supplier")
    assert field.related_model._meta.label == "partners.Partner"
    assert supplier.is_supplier


# --------------------------------------------------------------- the data


def test_parity_inventory_can_be_valued(stocked_chalk):
    """
    ★ **Improve** on MKS. There was **no cost anywhere on `item_stock`**, so a
    school could not say what its storerooms were worth.
    """
    field = Item._meta.get_field("unit_cost")
    assert field.get_internal_type() == "DecimalField"
    assert (field.max_digits, field.decimal_places) == (18, 4)

    report = stock_service.stock_report()
    assert report["total_value"] == Decimal("250.0000")


def test_parity_flags_are_booleans():
    """
    **Deprecate** MKS. `item_category.is_active varchar(255)`,
    `item_stock.is_active varchar(10)`, `item_issue.is_active varchar(10)`.
    """
    from apps.inventory.models import ItemCategory, Store

    for model in (Item, ItemCategory, Store):
        assert model._meta.get_field("is_active").get_internal_type() == "BooleanField"


def test_parity_timestamps_are_timestamps():
    """**Deprecate** MKS. `item_category.updated_at varchar(50)`."""
    from apps.inventory.models import ItemCategory

    assert ItemCategory._meta.get_field("updated_at").get_internal_type() == (
        "DateTimeField"
    )


# ------------------------------------------------------------------- linkage


def test_parity_issuing_moves_the_stock(stocked_chalk, main_store, teacher):
    """
    ★ **Improve** on MKS. `Issueitem::add()` wrote the issue row and left
    `item_stock` alone entirely — the stock ledger never learned that anything
    had gone out, so on-hand figures ignored every issue ever made.
    """
    before = stock_service.stock_on_hand(stocked_chalk, store=main_store)
    issue = stock_service.issue_item(
        item=stocked_chalk, store=main_store, issued_to=teacher, quantity=25
    )
    after = stock_service.stock_on_hand(stocked_chalk, store=main_store)

    assert after == before - 25
    assert issue.movements.filter(kind="issue").exists()


def test_parity_a_failed_issue_writes_nothing(stocked_chalk, main_store, teacher):
    """The issue and its movement are written together or not at all."""
    from apps.inventory.services.stock_service import InventoryError

    with pytest.raises(InventoryError):
        stock_service.issue_item(
            item=stocked_chalk, store=main_store, issued_to=teacher, quantity=999
        )
    assert not ItemIssue.objects.exists()
    assert stock_service.stock_on_hand(stocked_chalk) == 100


# -------------------------------------------------------------- permissions


def test_parity_stock_actions_are_authorised(seeded):
    """
    ★ **Deprecate** MKS. `Issueitem` had **one permission check across seven
    methods** — `create()`, `add()`, `delete()`, `getUser()` and `returnItem()`
    had none at all, so anyone authenticated could issue or return stock.
    """
    from apps.accounts.models import PermissionModule, Role

    for code in (
        "inventory.item",
        "inventory.stock",
        "inventory.store",
        "inventory.issue",
        "inventory.report",
    ):
        assert PermissionModule.objects.filter(code=code, is_active=True).exists()

    # Adjusting overrides the counted figure, so it needs approval.
    assert PermissionModule.objects.get(code="inventory.stock").supports_approve

    teacher_role = Role.objects.get(code="teacher")
    assert not teacher_role.permissions.filter(
        module__code__startswith="inventory."
    ).exists()
