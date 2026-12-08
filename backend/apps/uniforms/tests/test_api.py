"""API tests — routes, permissions, money-as-string, exports."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.uniforms.services import pos_service

pytestmark = pytest.mark.django_db


def _start(client, shop, learner=None):
    payload = {"store": shop.pk, "sold_on": "2026-03-02"}
    if learner:
        payload["learner"] = learner.pk
    else:
        payload["customer_name"] = "Walk-in"
    r = client.post(reverse("v1:uniforms:sale-list"), payload, format="json")
    assert r.status_code == 201, r.data
    return r.data


# ------------------------------------------------------------- the catalogue


def test_list_products(admin_client, shirt_m):
    r = admin_client.get(reverse("v1:uniforms:product-list"))
    assert r.status_code == 200
    row = next(x for x in r.data["results"] if x["code"] == "SHIRT")
    assert row["variant_count"] == 1


def test_creating_a_variant_creates_its_stock_item(admin_client, shirt):
    r = admin_client.post(
        reverse("v1:uniforms:variant-list"),
        {
            "product": shirt.pk,
            "size": "S",
            "colour": "White",
            "selling_price": "11.00",
            "unit_cost": "7.00",
            "reorder_level": 4,
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["item"] is not None
    assert r.data["item_code"] == "SHIRT-S-WHITE"
    assert isinstance(r.data["selling_price"], str), "API_CONVENTIONS §8"
    assert r.data["on_hand"] == 0


def test_a_duplicate_variant_is_a_conflict(admin_client, shirt, shirt_m):
    r = admin_client.post(
        reverse("v1:uniforms:variant-list"),
        {"product": shirt.pk, "size": "M", "colour": "White", "selling_price": "13.00"},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "variant_exists"


def test_repricing_a_variant(admin_client, shirt_m):
    r = admin_client.post(
        reverse("v1:uniforms:variant-pricing", args=[shirt_m.pk]),
        {"selling_price": "15.50", "unit_cost": "9.00"},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["selling_price"] == "15.5000"
    assert r.data["unit_cost"] == "9.0000"


def test_pricing_needs_something_to_set(admin_client, shirt_m):
    r = admin_client.post(
        reverse("v1:uniforms:variant-pricing", args=[shirt_m.pk]), {}, format="json"
    )
    assert r.status_code == 400


def test_deleting_a_variant_deactivates_it(admin_client, shirt_m):
    r = admin_client.delete(reverse("v1:uniforms:variant-detail", args=[shirt_m.pk]))
    assert r.status_code == 200
    assert r.data["is_active"] is False


def test_a_product_with_variants_cannot_be_deleted(admin_client, shirt, shirt_m):
    r = admin_client.delete(reverse("v1:uniforms:product-detail", args=[shirt.pk]))
    assert r.status_code == 409
    assert r.data["error"]["code"] == "product_has_variants"


# -------------------------------------------------------------------- a sale


def test_a_sale_is_started_filled_and_completed(
    admin_client, stocked_shirt_m, shop, chart, period
):
    """★ The whole counter flow legacy did inside a `GET` gated on `can_view`."""
    sale = _start(admin_client, shop)
    assert sale["status"] == "draft"
    assert sale["number"].startswith("UNI")

    r = admin_client.post(
        reverse("v1:uniforms:sale-add-line", args=[sale["id"]]),
        {"variant": stocked_shirt_m.pk, "quantity": 4},
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["total"] == "50.0000", "quantity x price, which legacy never did"

    r = admin_client.post(
        reverse("v1:uniforms:sale-complete", args=[sale["id"]]),
        {"amount_tendered": "60.00", "payment_method": "cash"},
        format="json",
    )
    assert r.status_code == 200, r.data
    assert r.data["status"] == "completed"
    # ★ Not the unit price minus zero.
    assert r.data["change_due"] == "10.0000"
    assert r.data["payment_method"] == "cash"
    assert r.data["journal_entry"] is not None


def test_a_client_cannot_post_its_own_total(
    admin_client, stocked_shirt_m, shop, chart, period
):
    """Every money field on a sale is derived, so a posted total is ignored."""
    sale = _start(admin_client, shop)
    admin_client.post(
        reverse("v1:uniforms:sale-add-line", args=[sale["id"]]),
        {"variant": stocked_shirt_m.pk, "quantity": 2, "total": "1.00"},
        format="json",
    )
    r = admin_client.get(reverse("v1:uniforms:sale-detail", args=[sale["id"]]))
    assert r.data["total"] == "25.0000"


def test_overselling_is_a_conflict(admin_client, stocked_shirt_m, shop):
    sale = _start(admin_client, shop)
    r = admin_client.post(
        reverse("v1:uniforms:sale-add-line", args=[sale["id"]]),
        {"variant": stocked_shirt_m.pk, "quantity": 500},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "insufficient_stock"


def test_a_line_can_be_removed(admin_client, stocked_shirt_m, shop):
    sale = _start(admin_client, shop)
    r = admin_client.post(
        reverse("v1:uniforms:sale-add-line", args=[sale["id"]]),
        {"variant": stocked_shirt_m.pk, "quantity": 2},
        format="json",
    )
    line_id = r.data["lines"][0]["id"]
    r = admin_client.delete(
        reverse("v1:uniforms:sale-remove-line", args=[sale["id"], line_id])
    )
    assert r.status_code == 200
    assert r.data["total"] == "0.0000"


def test_the_lines_of_a_sale_are_listable(admin_client, stocked_shirt_m, shop):
    sale = _start(admin_client, shop)
    admin_client.post(
        reverse("v1:uniforms:sale-add-line", args=[sale["id"]]),
        {"variant": stocked_shirt_m.pk, "quantity": 2},
        format="json",
    )
    r = admin_client.get(reverse("v1:uniforms:sale-lines", args=[sale["id"]]))
    assert r.status_code == 200
    assert r.data[0]["variant_label"] == "School Shirt M White"


def test_a_short_tender_is_a_conflict(admin_client, stocked_shirt_m, shop, chart, period):
    sale = _start(admin_client, shop)
    admin_client.post(
        reverse("v1:uniforms:sale-add-line", args=[sale["id"]]),
        {"variant": stocked_shirt_m.pk, "quantity": 4},
        format="json",
    )
    r = admin_client.post(
        reverse("v1:uniforms:sale-complete", args=[sale["id"]]),
        {"amount_tendered": "10.00"},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "insufficient_tender"


def test_a_completed_sale_cannot_be_deleted(
    admin_client, stocked_shirt_m, shop, chart, period
):
    sale = _start(admin_client, shop)
    admin_client.post(
        reverse("v1:uniforms:sale-add-line", args=[sale["id"]]),
        {"variant": stocked_shirt_m.pk, "quantity": 1},
        format="json",
    )
    admin_client.post(
        reverse("v1:uniforms:sale-complete", args=[sale["id"]]),
        {"amount_tendered": "12.50"},
        format="json",
    )
    r = admin_client.delete(reverse("v1:uniforms:sale-detail", args=[sale["id"]]))
    assert r.status_code == 409
    assert r.data["error"]["code"] == "sale_not_draft"


def test_a_draft_can_be_discarded(admin_client, shop):
    sale = _start(admin_client, shop)
    r = admin_client.delete(reverse("v1:uniforms:sale-detail", args=[sale["id"]]))
    assert r.status_code == 204


def test_voiding_a_sale(admin_client, stocked_shirt_m, shop, learner, chart, period):
    sale = _start(admin_client, shop, learner=learner)
    admin_client.post(
        reverse("v1:uniforms:sale-add-line", args=[sale["id"]]),
        {"variant": stocked_shirt_m.pk, "quantity": 2},
        format="json",
    )
    admin_client.post(
        reverse("v1:uniforms:sale-complete", args=[sale["id"]]),
        {"amount_tendered": "0", "on_account": True},
        format="json",
    )
    r = admin_client.post(
        reverse("v1:uniforms:sale-void", args=[sale["id"]]),
        {"reason": "Wrong size"},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["status"] == "voided"


def test_sales_can_be_filtered_and_searched(
    admin_client, stocked_shirt_m, shop, chart, period
):
    _start(admin_client, shop)
    r = admin_client.get(reverse("v1:uniforms:sale-list"), {"status": "draft"})
    assert r.status_code == 200
    assert r.data["count"] == 1

    r = admin_client.get(reverse("v1:uniforms:sale-list"), {"search": "Walk-in"})
    assert r.data["count"] == 1

    r = admin_client.get(reverse("v1:uniforms:sale-list"), {"status": "completed"})
    assert r.data["count"] == 0


# --------------------------------------------------------------- receipting


def test_receiving_a_payment_with_allocations(
    admin_client, stocked_shirt_m, shop, learner, chart, period
):
    sale = _start(admin_client, shop, learner=learner)
    admin_client.post(
        reverse("v1:uniforms:sale-add-line", args=[sale["id"]]),
        {"variant": stocked_shirt_m.pk, "quantity": 4},
        format="json",
    )
    admin_client.post(
        reverse("v1:uniforms:sale-complete", args=[sale["id"]]),
        {"amount_tendered": "0", "on_account": True},
        format="json",
    )
    r = admin_client.post(
        reverse("v1:uniforms:payment-list"),
        {
            "learner": learner.pk,
            "amount": "30.00",
            "received_on": "2026-03-10",
            "method": "cash",
            "allocations": [{"sale": sale["id"], "amount": "30.00"}],
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["number"].startswith("UPY")
    assert r.data["unallocated"] == "0.0000"
    assert isinstance(r.data["amount"], str), "API_CONVENTIONS §8"


def test_over_allocating_is_a_conflict(
    admin_client, stocked_shirt_m, shop, learner, chart, period
):
    sale = _start(admin_client, shop, learner=learner)
    admin_client.post(
        reverse("v1:uniforms:sale-add-line", args=[sale["id"]]),
        {"variant": stocked_shirt_m.pk, "quantity": 1},
        format="json",
    )
    admin_client.post(
        reverse("v1:uniforms:sale-complete", args=[sale["id"]]),
        {"amount_tendered": "0", "on_account": True},
        format="json",
    )
    r = admin_client.post(
        reverse("v1:uniforms:payment-list"),
        {
            "learner": learner.pk,
            "amount": "100.00",
            "allocations": [{"sale": sale["id"], "amount": "100.00"}],
        },
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "exceeds_sale_balance"


def test_a_payment_cannot_be_edited(admin_client, learner, chart, period):
    payment = pos_service.receive_payment(learner=learner, amount=Decimal("10.00"))
    r = admin_client.put(
        reverse("v1:uniforms:payment-detail", args=[payment.pk]),
        {"amount": "999.00"},
        format="json",
    )
    assert r.status_code == 405


# ------------------------------------------------------------------ reports


def test_stock_levels(admin_client, stocked_shirt_m, stocked_shirt_l, shop):
    r = admin_client.get(reverse("v1:uniforms:stock"), {"store": shop.pk})
    assert r.status_code == 200
    assert r.data["total_at_cost"] == "580.0000"
    assert isinstance(r.data["rows"][0]["value_at_retail"], str), "API_CONVENTIONS §8"


def test_stock_levels_export(admin_client, stocked_shirt_m, shop):
    r = admin_client.get(
        reverse("v1:uniforms:stock"), {"store": shop.pk, "export": "csv"}
    )
    assert r.status_code == 200
    assert r["Content-Type"] == "text/csv"
    body = r.content.decode()
    assert "SHIRT-M-WHITE" in body and "TOTAL" in body


def test_the_statement_needs_a_learner(admin_client):
    r = admin_client.get(reverse("v1:uniforms:statement"))
    assert r.status_code == 400
    assert r.data["error"]["code"] == "learner_required"


def test_a_bad_date_is_a_400(admin_client, learner):
    r = admin_client.get(
        reverse("v1:uniforms:statement"),
        {"learner": learner.pk, "date_from": "not-a-date"},
    )
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_date"


def test_the_statement(admin_client, stocked_shirt_m, shop, learner, chart, period):
    sale = _start(admin_client, shop, learner=learner)
    admin_client.post(
        reverse("v1:uniforms:sale-add-line", args=[sale["id"]]),
        {"variant": stocked_shirt_m.pk, "quantity": 3},
        format="json",
    )
    admin_client.post(
        reverse("v1:uniforms:sale-complete", args=[sale["id"]]),
        {"amount_tendered": "0", "on_account": True},
        format="json",
    )
    r = admin_client.get(reverse("v1:uniforms:statement"), {"learner": learner.pk})
    assert r.status_code == 200
    assert r.data["closing_balance"] == "37.5000", "cents, unlike decimal(10,0)"


def test_the_statement_exports(admin_client, learner, chart, period):
    pos_service.receive_payment(
        learner=learner, amount=Decimal("15.00"), received_on=date(2026, 3, 4)
    )
    r = admin_client.get(
        reverse("v1:uniforms:statement"), {"learner": learner.pk, "export": "csv"}
    )
    assert r.status_code == 200
    assert "CLOSING BALANCE" in r.content.decode()


def test_the_sales_report(admin_client, stocked_shirt_m, shop, chart, period):
    sale = _start(admin_client, shop)
    admin_client.post(
        reverse("v1:uniforms:sale-add-line", args=[sale["id"]]),
        {"variant": stocked_shirt_m.pk, "quantity": 4},
        format="json",
    )
    admin_client.post(
        reverse("v1:uniforms:sale-complete", args=[sale["id"]]),
        {"amount_tendered": "50.00"},
        format="json",
    )
    r = admin_client.get(reverse("v1:uniforms:sales-report"))
    assert r.status_code == 200
    assert r.data["total_margin"] == "18.0000"


def test_the_sales_report_exports(admin_client, chart, period):
    r = admin_client.get(reverse("v1:uniforms:sales-report"), {"export": "csv"})
    assert r.status_code == 200
    assert r["Content-Type"] == "text/csv"


# -------------------------------------------------------------- permissions


def test_a_cashier_can_sell(cashier_client, stocked_shirt_m, shop, chart, period):
    """
    ★ MKS granted Cashier uniform permissions that had no effect, because the
    controllers checked the Academics `class` code instead (Blueprint §4.3).
    """
    sale = _start(cashier_client, shop)
    r = cashier_client.post(
        reverse("v1:uniforms:sale-add-line", args=[sale["id"]]),
        {"variant": stocked_shirt_m.pk, "quantity": 1},
        format="json",
    )
    assert r.status_code == 201
    r = cashier_client.post(
        reverse("v1:uniforms:sale-complete", args=[sale["id"]]),
        {"amount_tendered": "12.50"},
        format="json",
    )
    assert r.status_code == 200


def test_a_cashier_cannot_void_a_sale(
    cashier_client, admin_client, stocked_shirt_m, shop, learner, chart, period
):
    """Voiding reverses a ledger posting, so it is an `approve` the Cashier lacks."""
    sale = _start(cashier_client, shop, learner=learner)
    cashier_client.post(
        reverse("v1:uniforms:sale-add-line", args=[sale["id"]]),
        {"variant": stocked_shirt_m.pk, "quantity": 1},
        format="json",
    )
    cashier_client.post(
        reverse("v1:uniforms:sale-complete", args=[sale["id"]]),
        {"amount_tendered": "0", "on_account": True},
        format="json",
    )
    r = cashier_client.post(
        reverse("v1:uniforms:sale-void", args=[sale["id"]]), {}, format="json"
    )
    assert r.status_code == 403


def test_a_cashier_cannot_change_the_price_list(cashier_client, shirt_m):
    """Selling is not the same authority as setting what things cost."""
    r = cashier_client.post(
        reverse("v1:uniforms:variant-pricing", args=[shirt_m.pk]),
        {"selling_price": "1.00"},
        format="json",
    )
    assert r.status_code == 403


def test_a_teacher_is_locked_out(teacher_client, shop, shirt_m):
    """`HasModulePermission` fails closed — no uniform grant, no access."""
    assert teacher_client.get(reverse("v1:uniforms:sale-list")).status_code == 403
    assert teacher_client.get(reverse("v1:uniforms:stock")).status_code == 403
    assert teacher_client.get(reverse("v1:uniforms:variant-list")).status_code == 403


def test_anonymous_is_rejected(shop):
    from rest_framework.test import APIClient

    r = APIClient().get(reverse("v1:uniforms:sale-list"))
    assert r.status_code in (401, 403)


# ------------------------------------------------------------------ the audit


def test_a_malformed_filter_is_a_400(admin_client, shop):
    for name, params in (
        ("stock", {"store": "abc"}),
        ("stock", {"product": "abc"}),
        ("statement", {"learner": "abc"}),
        ("sales-report", {"store": "abc"}),
    ):
        response = admin_client.get(reverse(f"v1:uniforms:{name}"), params)
        assert response.status_code == 400, (name, params)
