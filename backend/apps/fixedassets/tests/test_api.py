"""API tests — routes, permissions, money-as-string, exports."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.fixedassets.services import depreciation_service

pytestmark = pytest.mark.django_db

FULL_YEAR = {"period_start": date(2026, 1, 1), "period_end": date(2026, 12, 31)}


# ------------------------------------------------------------------- methods


def test_a_reducing_balance_method_needs_a_rate(accountant_client):
    """Legacy let every parameter be blank, because none of them were read."""
    r = accountant_client.post(
        reverse("v1:fixedassets:method-list"),
        {"name": "Bad", "basis": "reducing_balance"},
        format="json",
    )
    assert r.status_code == 400
    assert "annual_rate" in r.data["error"]["details"]


def test_a_units_method_needs_total_units(accountant_client):
    r = accountant_client.post(
        reverse("v1:fixedassets:method-list"),
        {"name": "Bad units", "basis": "units_of_production"},
        format="json",
    )
    assert r.status_code == 400


def test_a_straight_line_method_needs_a_rate_or_a_life(accountant_client):
    r = accountant_client.post(
        reverse("v1:fixedassets:method-list"),
        {"name": "Bad SL", "basis": "straight_line"},
        format="json",
    )
    assert r.status_code == 400

    ok = accountant_client.post(
        reverse("v1:fixedassets:method-list"),
        {"name": "Good SL", "basis": "straight_line", "useful_life_years": 4},
        format="json",
    )
    assert ok.status_code == 201


# -------------------------------------------------------------------- assets


def test_register_an_asset_through_the_api(accountant_client, category):
    r = accountant_client.post(
        reverse("v1:fixedassets:asset-list"),
        {
            "name": "Projector",
            "category": category.pk,
            "cost": "2500",
            "residual_value": "250",
            "purchase_date": "2026-01-15",
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["code"].startswith("FA")
    assert r.data["cost"] == "2500.0000"
    assert isinstance(r.data["cost"], str), "API_CONVENTIONS §8"
    assert r.data["is_capitalised"] is True


def test_a_residual_above_cost_is_a_409(accountant_client, category):
    r = accountant_client.post(
        reverse("v1:fixedassets:asset-list"),
        {
            "name": "Odd",
            "category": category.pk,
            "cost": "100",
            "residual_value": "500",
            "purchase_date": "2026-01-15",
        },
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "residual_above_cost"


def test_dispose_through_the_api(accountant_client, asset, chart, period):
    r = accountant_client.post(
        reverse("v1:fixedassets:asset-dispose", args=[asset.pk]),
        {"kind": "sale", "disposal_date": "2026-12-31", "proceeds": "9500"},
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["gain_or_loss"] == "-500.0000"  # NBV 10,000, sold for 9,500
    assert r.data["journal_entry_number"] is not None


def test_a_scrap_with_proceeds_is_a_409(accountant_client, asset, chart, period):
    r = accountant_client.post(
        reverse("v1:fixedassets:asset-dispose", args=[asset.pk]),
        {"kind": "scrap", "disposal_date": "2026-06-30", "proceeds": "100"},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "proceeds_without_sale"


def test_transfer_through_the_api(accountant_client, asset, db):
    from apps.staff.models import Department

    department = Department.objects.create(name="SCIENCE")
    r = accountant_client.post(
        reverse("v1:fixedassets:asset-transfer", args=[asset.pk]),
        {"department": department.pk, "location": "Lab 2"},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["department_name"] == "SCIENCE"


# ---------------------------------------------------------------------- runs


def test_preview_a_run(accountant_client, asset):
    r = accountant_client.get(
        reverse("v1:fixedassets:run-preview"),
        {"period_start": "2026-01-01", "period_end": "2026-12-31"},
    )
    assert r.status_code == 200
    assert r.data["total"] == "1800.0000"
    assert r.data["rows"][0]["amount"] == "1800.0000"


def test_preview_requires_a_period(accountant_client, asset):
    r = accountant_client.get(reverse("v1:fixedassets:run-preview"))
    assert r.status_code == 400
    assert r.data["error"]["code"] == "period_required"


def test_create_and_post_a_run(accountant_client, asset, chart, period):
    created = accountant_client.post(
        reverse("v1:fixedassets:run-list"),
        {"period_start": "2026-01-01", "period_end": "2026-12-31"},
        format="json",
    )
    assert created.status_code == 201
    assert created.data["status"] == "draft"
    assert created.data["total"] == "1800.0000"

    posted = accountant_client.post(
        reverse("v1:fixedassets:run-post-run", args=[created.data["id"]])
    )
    assert posted.status_code == 200
    assert posted.data["status"] == "posted"
    assert posted.data["journal_entry_number"] is not None


def test_an_overlapping_run_is_a_409(accountant_client, asset, chart, period):
    created = accountant_client.post(
        reverse("v1:fixedassets:run-list"),
        {"period_start": "2026-01-01", "period_end": "2026-12-31"},
        format="json",
    )
    accountant_client.post(
        reverse("v1:fixedassets:run-post-run", args=[created.data["id"]])
    )
    r = accountant_client.post(
        reverse("v1:fixedassets:run-list"),
        {"period_start": "2026-06-01", "period_end": "2027-05-31"},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "period_overlaps"


def test_a_posted_run_cannot_be_deleted(accountant_client, asset, chart, period):
    created = accountant_client.post(
        reverse("v1:fixedassets:run-list"),
        {"period_start": "2026-01-01", "period_end": "2026-12-31"},
        format="json",
    )
    accountant_client.post(
        reverse("v1:fixedassets:run-post-run", args=[created.data["id"]])
    )
    r = accountant_client.delete(
        reverse("v1:fixedassets:run-detail", args=[created.data["id"]])
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "run_is_posted"


def test_a_run_over_an_unwired_category_cannot_post(
    accountant_client, unwired_category, chart, period
):
    from apps.fixedassets.services import asset_service

    asset_service.register_asset(
        name="Unwired", category=unwired_category, cost=Decimal("1000"),
        purchase_date=date(2026, 1, 1),
    )
    created = accountant_client.post(
        reverse("v1:fixedassets:run-list"),
        {"period_start": "2026-01-01", "period_end": "2026-12-31"},
        format="json",
    )
    r = accountant_client.post(
        reverse("v1:fixedassets:run-post-run", args=[created.data["id"]])
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "category_not_wired"


# ------------------------------------------------------------------- reports


def test_asset_register_report(accountant_client, asset, chart, period):
    run = depreciation_service.create_run(**FULL_YEAR)
    depreciation_service.post_run(run=run)

    r = accountant_client.get(reverse("v1:fixedassets:register"))
    assert r.status_code == 200
    assert r.data["total_cost"] == "10000.0000"
    assert r.data["total_net_book_value"] == "8200.0000"


def test_asset_register_csv_export(accountant_client, asset):
    r = accountant_client.get(reverse("v1:fixedassets:register"), {"export": "csv"})
    assert r.status_code == 200 and r["Content-Type"] == "text/csv"
    assert "TOTAL" in r.content.decode()


def test_depreciation_schedule(accountant_client, asset, chart, period):
    run = depreciation_service.create_run(**FULL_YEAR)
    depreciation_service.post_run(run=run)

    r = accountant_client.get(reverse("v1:fixedassets:schedule"), {"asset": asset.pk})
    assert r.status_code == 200
    assert len(r.data["rows"]) == 1
    assert r.data["rows"][0]["net_book_value"] == "8200.0000"


def test_depreciation_schedule_requires_an_asset(accountant_client):
    r = accountant_client.get(reverse("v1:fixedassets:schedule"))
    assert r.status_code == 400
    assert r.data["error"]["code"] == "asset_required"


def test_schedule_csv_export(accountant_client, asset, chart, period):
    run = depreciation_service.create_run(**FULL_YEAR)
    depreciation_service.post_run(run=run)
    r = accountant_client.get(
        reverse("v1:fixedassets:schedule"), {"asset": asset.pk, "export": "csv"}
    )
    assert r.status_code == 200 and r["Content-Type"] == "text/csv"


# --------------------------------------------------------------- permissions


def test_a_teacher_sees_no_fixed_assets(teacher_client, asset):
    """
    MKS gated every fixed-asset controller on `hasPrivilege('class', …)` — the
    Academics class permission — and `Asset::edit()` had no gate at all.
    """
    for name in ["asset-list", "category-list", "method-list", "run-list", "disposal-list"]:
        assert teacher_client.get(reverse(f"v1:fixedassets:{name}")).status_code == 403
    assert teacher_client.get(reverse("v1:fixedassets:register")).status_code == 403


def test_an_accountant_can_post_a_run(accountant_client, asset, chart, period):
    """
    Posting a run is an `approve` action. Read-write alone would leave the
    accountant able to prepare a run but not post it.
    """
    created = accountant_client.post(
        reverse("v1:fixedassets:run-list"),
        {"period_start": "2026-01-01", "period_end": "2026-12-31"},
        format="json",
    )
    assert accountant_client.post(
        reverse("v1:fixedassets:run-post-run", args=[created.data["id"]])
    ).status_code == 200
