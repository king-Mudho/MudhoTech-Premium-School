"""API tests — routes, permissions, money-as-string, exports."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.inventory.services import stock_service

pytestmark = pytest.mark.django_db


# --------------------------------------------------------------------- items


def test_list_items_shows_stock_on_hand(admin_client, stocked_chalk):
    r = admin_client.get(reverse("v1:inventory:item-list"))
    assert r.status_code == 200
    row = next(x for x in r.data["results"] if x["code"] == "ITM0001")
    assert row["on_hand"] == 100
    assert isinstance(row["unit_cost"], str), "API_CONVENTIONS §8"


def test_an_item_with_history_cannot_be_deleted(admin_client, stocked_chalk):
    r = admin_client.delete(
        reverse("v1:inventory:item-detail", args=[stocked_chalk.pk])
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "item_has_movements"


# ---------------------------------------------------------------- movements


def test_receive_stock(admin_client, chalk, main_store, supplier):
    r = admin_client.post(
        reverse("v1:inventory:movement-receive"),
        {
            "item": chalk.pk,
            "store": main_store.pk,
            "quantity": 60,
            "supplier": supplier.pk,
            "unit_cost": "2.75",
            "moved_on": "2026-03-01",
        },
        format="json",
    )
    assert r.status_code == 201
    assert r.data["kind"] == "receipt"
    assert r.data["signed_quantity"] == 60


def test_an_adjustment_needs_a_reason(admin_client, stocked_chalk, main_store):
    r = admin_client.post(
        reverse("v1:inventory:movement-adjust"),
        {
            "item": stocked_chalk.pk,
            "store": main_store.pk,
            "quantity": 5,
            "increase": False,
        },
        format="json",
    )
    assert r.status_code == 400


def test_adjust_stock(admin_client, stocked_chalk, main_store):
    r = admin_client.post(
        reverse("v1:inventory:movement-adjust"),
        {
            "item": stocked_chalk.pk,
            "store": main_store.pk,
            "quantity": 6,
            "increase": False,
            "reason": "Stock count",
        },
        format="json",
    )
    assert r.status_code == 201
    assert r.data["signed_quantity"] == -6


def test_transfer_between_stores(admin_client, stocked_chalk, main_store, annex):
    r = admin_client.post(
        reverse("v1:inventory:movement-transfer"),
        {
            "item": stocked_chalk.pk,
            "from_store": main_store.pk,
            "to_store": annex.pk,
            "quantity": 30,
        },
        format="json",
    )
    assert r.status_code == 201
    assert r.data["out"]["signed_quantity"] == -30
    assert r.data["in"]["signed_quantity"] == 30


def test_a_transfer_out_of_an_empty_store_is_a_409(
    admin_client, stocked_chalk, main_store, annex
):
    r = admin_client.post(
        reverse("v1:inventory:movement-transfer"),
        {
            "item": stocked_chalk.pk,
            "from_store": annex.pk,
            "to_store": main_store.pk,
            "quantity": 5,
        },
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "insufficient_stock"


def test_movements_cannot_be_posted_directly(admin_client, stocked_chalk):
    """
    Each movement is created by the action that caused it, so a receipt, an
    issue and an adjustment cannot be confused for one another.
    """
    r = admin_client.post(
        reverse("v1:inventory:movement-list"), {"quantity": 5}, format="json"
    )
    assert r.status_code == 405


# ------------------------------------------------------------------- issues


def test_issue_an_item(admin_client, stocked_projector, main_store, teacher):
    r = admin_client.post(
        reverse("v1:inventory:issue-list"),
        {
            "item": stocked_projector.pk,
            "store": main_store.pk,
            "issued_to": teacher.pk,
            "quantity": 1,
            "issued_on": "2026-03-05",
            "due_on": "2026-03-12",
        },
        format="json",
    )
    assert r.status_code == 201
    assert r.data["is_outstanding"] is True
    assert r.data["quantity_outstanding"] == 1
    assert r.data["returned_on"] is None


def test_issuing_more_than_held_is_a_409(
    admin_client, stocked_chalk, main_store, teacher
):
    r = admin_client.post(
        reverse("v1:inventory:issue-list"),
        {
            "item": stocked_chalk.pk,
            "store": main_store.pk,
            "issued_to": teacher.pk,
            "quantity": 500,
        },
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "insufficient_stock"


def test_return_keeps_the_due_date(
    admin_client, stocked_projector, main_store, teacher
):
    """★ The due date is not overwritten by the return."""
    issue = stock_service.issue_item(
        item=stocked_projector, store=main_store, issued_to=teacher, quantity=1,
        issued_on=date(2026, 3, 5), due_on=date(2026, 3, 12),
    )
    r = admin_client.post(
        reverse("v1:inventory:issue-return-item", args=[issue.pk]),
        {"returned_on": "2026-03-20"},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["due_on"] == "2026-03-12"
    assert r.data["returned_on"] == "2026-03-20"
    assert r.data["is_outstanding"] is False


def test_a_partial_return_leaves_it_open(
    admin_client, stocked_chalk, main_store, teacher
):
    issue = stock_service.issue_item(
        item=stocked_chalk, store=main_store, issued_to=teacher, quantity=10
    )
    r = admin_client.post(
        reverse("v1:inventory:issue-return-item", args=[issue.pk]),
        {"quantity": 4},
        format="json",
    )
    assert r.data["is_outstanding"] is True
    assert r.data["quantity_outstanding"] == 6


def test_returning_too_much_is_a_409(admin_client, stocked_chalk, main_store, teacher):
    issue = stock_service.issue_item(
        item=stocked_chalk, store=main_store, issued_to=teacher, quantity=5
    )
    r = admin_client.post(
        reverse("v1:inventory:issue-return-item", args=[issue.pk]),
        {"quantity": 9},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "exceeds_issued"


def test_issues_can_be_filtered_to_outstanding(
    admin_client, stocked_chalk, stocked_projector, main_store, teacher
):
    out = stock_service.issue_item(
        item=stocked_projector, store=main_store, issued_to=teacher, quantity=1
    )
    closed = stock_service.issue_item(
        item=stocked_chalk, store=main_store, issued_to=teacher, quantity=5
    )
    stock_service.return_item(issue=closed)

    r = admin_client.get(reverse("v1:inventory:issue-list"), {"outstanding": "true"})
    assert [row["id"] for row in r.data["results"]] == [out.pk]


# ------------------------------------------------------------------ reports


def test_the_stock_report(admin_client, stocked_chalk):
    r = admin_client.get(reverse("v1:inventory:stock"))
    assert r.status_code == 200
    assert r.data["total_value"] == "250.0000"


def test_the_reorder_report(admin_client, chalk, main_store):
    stock_service.receive_stock(item=chalk, store=main_store, quantity=8)
    r = admin_client.get(reverse("v1:inventory:stock"), {"low": "true"})
    assert len(r.data["rows"]) == 1
    assert r.data["rows"][0]["below_reorder"] is True


def test_stock_csv_export(admin_client, stocked_chalk):
    r = admin_client.get(reverse("v1:inventory:stock"), {"export": "csv"})
    assert r.status_code == 200 and r["Content-Type"] == "text/csv"
    assert "TOTAL" in r.content.decode()


def test_the_movement_ledger(admin_client, stocked_chalk, main_store):
    stock_service.record_movement(
        item=stocked_chalk, store=main_store, kind="issue", quantity=20
    )
    r = admin_client.get(
        reverse("v1:inventory:ledger"), {"item": stocked_chalk.pk}
    )
    assert r.status_code == 200
    assert r.data["closing"] == 80


def test_the_ledger_requires_an_item(admin_client, stocked_chalk):
    r = admin_client.get(reverse("v1:inventory:ledger"))
    assert r.status_code == 400
    assert r.data["error"]["code"] == "item_required"


def test_outstanding_issues_report(
    admin_client, stocked_projector, main_store, teacher
):
    stock_service.issue_item(
        item=stocked_projector, store=main_store, issued_to=teacher, quantity=1
    )
    r = admin_client.get(reverse("v1:inventory:outstanding"))
    assert r.status_code == 200
    assert r.data["total_outstanding"] == 1


def test_a_malformed_date_is_a_400(admin_client, stocked_chalk):
    r = admin_client.get(reverse("v1:inventory:stock"), {"as_of": "01-03-2026"})
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_date"


# --------------------------------------------------------------- permissions


def test_a_teacher_cannot_touch_stock(teacher_client, stocked_chalk, main_store):
    """
    `Issueitem` had **one permission check across seven methods** — `create()`,
    `add()`, `delete()`, `getUser()` and `returnItem()` had none at all.
    """
    assert teacher_client.get(reverse("v1:inventory:item-list")).status_code == 403
    assert teacher_client.post(
        reverse("v1:inventory:movement-receive"),
        {"item": stocked_chalk.pk, "store": main_store.pk, "quantity": 5},
        format="json",
    ).status_code == 403
    assert teacher_client.get(reverse("v1:inventory:stock")).status_code == 403


# ------------------------------------------------------------------ the audit


def test_a_store_or_category_in_use_cannot_be_deleted(
    admin_client, stocked_chalk, main_store, stationery
):
    """BR-INV-010. Refused with a reason, not a server error."""
    response = admin_client.delete(reverse("v1:inventory:store-detail", args=[main_store.pk]))
    assert response.status_code == 409
    assert response.data["error"]["code"] == "store_in_use"

    response = admin_client.delete(
        reverse("v1:inventory:category-detail", args=[stationery.pk])
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "category_in_use"


def test_a_malformed_filter_is_a_400(admin_client, stocked_chalk):
    for name, params in (
        ("stock", {"store": "abc"}),
        ("stock", {"category": "abc"}),
        ("ledger", {"item": "abc"}),
        ("ledger", {"item": stocked_chalk.pk, "store": "abc"}),
    ):
        response = admin_client.get(reverse(f"v1:inventory:{name}"), params)
        assert response.status_code == 400, (name, params)
