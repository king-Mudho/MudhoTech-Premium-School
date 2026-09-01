"""
The reporting endpoints, and the catalogue that lists them.

★ The catalogue is the structural fix for legacy's broken menu: every entry
names the route it resolves to, and a test walks the whole list. Legacy's
sidebar linked **seven** `Fixedassetsreports` methods to a controller that
defined **four**.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.reporting.services import catalogue_service

pytestmark = pytest.mark.django_db

BASE = "/api/v1/reports"


# --------------------------------------------------------- ★ the catalogue


def test_every_catalogue_entry_resolves_to_a_real_endpoint():
    """
    ★ BR-RPT-003 — the check legacy's menu had no way to make.

    It would have caught three dead links in the Fixed Assets Reports submenu
    alone: `asset_type_listing`, `depreciation_method_listing` and
    `physical_location_listing` had no controller method and no view file.
    """
    broken = catalogue_service.broken_entries()

    assert broken == [], (
        "these catalogue entries point at routes that do not exist: "
        + ", ".join(report.key for report in broken)
    )


def test_every_entry_names_a_permission_module():
    """★ BR-RPT-004. The menu and the API cannot disagree about who may look."""
    for report in catalogue_service.CATALOGUE:
        assert report.module, report.key
        assert report.action in ("view", "add", "change", "delete", "approve")


def test_the_catalogue_lists_reports_grouped(admin_client):
    response = admin_client.get(f"{BASE}/")

    assert response.status_code == 200
    groups = {group["key"] for group in response.json()}
    assert groups == {"financial", "fixed_assets", "general", "bi"}


def test_a_catalogue_entry_carries_its_path(admin_client):
    response = admin_client.get(f"{BASE}/?group=financial")

    entry = next(row for row in response.json() if row["key"] == "cash_flow")
    assert entry["path"] == f"{BASE}/cash-flow/"
    assert entry["parameters"] == ["date_from", "date_to"]
    assert entry["exportable"] is True


def test_the_catalogue_offers_only_what_you_may_open(teacher_client, admin_client):
    """
    ★ A teacher holds no `reporting.financial` grant, so the financial group is
    not offered — rather than offered and then refused.
    """
    theirs = teacher_client.get(f"{BASE}/").json()
    keys = {row["key"] for group in theirs for row in group["reports"]}

    assert "cash_flow" not in keys
    assert "balance_sheet" not in keys

    mine = {
        row["key"] for group in admin_client.get(f"{BASE}/").json()
        for row in group["reports"]
    }
    assert "cash_flow" in mine


def test_an_anonymous_caller_is_offered_nothing():
    from rest_framework.test import APIClient

    response = APIClient().get(f"{BASE}/")
    assert response.status_code in (401, 403)


# --------------------------------------------------------- ★ the cash flow


def test_the_cash_flow_endpoint(admin_client, chart, period, post, d, c):
    post(on=date(2026, 3, 1), lines=[d("1100", 1000), c("4000", 1000)])

    response = admin_client.get(
        f"{BASE}/cash-flow/?date_from=2026-01-01&date_to=2026-12-31"
    )

    assert response.status_code == 200
    body = response.json()
    assert body["reconciles"] is True
    assert body["movement"] == "1000.0000"
    assert body["operating"]["total"] == "1000.0000"


def test_the_cash_flow_needs_a_date_range(admin_client, chart, period):
    response = admin_client.get(f"{BASE}/cash-flow/")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "date_required"


def test_the_cash_flow_rejects_a_bad_date(admin_client, chart, period):
    response = admin_client.get(
        f"{BASE}/cash-flow/?date_from=nonsense&date_to=2026-12-31"
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_date"


def test_the_cash_flow_rejects_a_backwards_range(admin_client, chart, period):
    response = admin_client.get(
        f"{BASE}/cash-flow/?date_from=2026-12-31&date_to=2026-01-01"
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "range_backwards"


def test_the_cash_flow_as_csv(admin_client, chart, period, post, d, c):
    post(on=date(2026, 3, 1), lines=[d("1100", 1000), c("4000", 1000)])

    response = admin_client.get(
        f"{BASE}/cash-flow/?date_from=2026-01-01&date_to=2026-12-31&export=csv"
    )

    assert response.status_code == 200
    assert response["Content-Type"] == "text/csv"
    text = response.content.decode()
    assert "Surplus" in text
    assert "Reconciles" in text


def test_a_teacher_cannot_read_the_cash_flow(teacher_client, chart, period):
    """`HasModulePermission` fails closed — legacy checked nothing here."""
    response = teacher_client.get(
        f"{BASE}/cash-flow/?date_from=2026-01-01&date_to=2026-12-31"
    )
    assert response.status_code == 403


def test_an_accountant_can_read_the_cash_flow(accountant_client, chart, period):
    response = accountant_client.get(
        f"{BASE}/cash-flow/?date_from=2026-01-01&date_to=2026-12-31"
    )
    assert response.status_code == 200


# ------------------------------------------------------ ★ the statement pack


def test_the_statement_pack(admin_client, chart, period, post, d, c):
    post(on=date(2026, 3, 1), lines=[d("1100", 1000), c("4000", 1000)])

    response = admin_client.get(
        f"{BASE}/statements/?date_from=2026-01-01&date_to=2026-12-31"
    )

    assert response.status_code == 200
    body = response.json()
    assert set(body) >= {
        "trial_balance", "income_statement", "balance_sheet", "cash_flow",
        "checks", "consistent",
    }
    assert body["consistent"] is True


def test_every_consistency_check_is_reported(admin_client, chart, period, post, d, c):
    """
    ★ The checks legacy printed the inputs to and never made. `trialbal.php`
    accumulated a debit total and a credit total, printed them side by side, and
    never compared them.
    """
    post(on=date(2026, 3, 1), lines=[d("1100", 1000), c("4000", 1000)])

    body = admin_client.get(
        f"{BASE}/statements/?date_from=2026-01-01&date_to=2026-12-31"
    ).json()

    names = {check["name"] for check in body["checks"]}
    assert "The trial balance balances" in names
    assert "The balance sheet balances" in names
    assert "The cash flow ties to the cash accounts" in names
    assert all(check["passed"] for check in body["checks"])


def test_the_pack_rejects_a_backwards_range(admin_client, chart, period):
    response = admin_client.get(
        f"{BASE}/statements/?date_from=2026-12-31&date_to=2026-01-01"
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "range_backwards"


def test_a_teacher_cannot_read_the_statements(teacher_client, chart, period):
    response = teacher_client.get(
        f"{BASE}/statements/?date_from=2026-01-01&date_to=2026-12-31"
    )
    assert response.status_code == 403


# ------------------------------------------------------ ★ the asset listings


def test_the_asset_listing_groups_by_category(admin_client, desk):
    response = admin_client.get(f"{BASE}/asset-listings/?group_by=category")

    assert response.status_code == 200
    body = response.json()
    assert body["group_label"] == "Category"
    assert body["total_assets"] == 1
    assert body["groups"][0]["label"] == "FURN Furniture"
    assert body["total_cost"] == "1000.0000"


def test_the_asset_listing_groups_by_location(admin_client, desk):
    """★ `physical_location_listing` — one of legacy's three 404 menu links."""
    response = admin_client.get(f"{BASE}/asset-listings/?group_by=location")

    assert response.status_code == 200
    assert response.json()["groups"][0]["label"] == "Staff room"


def test_the_asset_listing_groups_by_method(admin_client, desk):
    """★ `depreciation_method_listing` — another of the three."""
    response = admin_client.get(f"{BASE}/asset-listings/?group_by=method")

    assert response.status_code == 200
    assert response.json()["groups"][0]["label"] == "Straight line 5 years"


def test_an_unknown_grouping_is_refused(admin_client, desk):
    response = admin_client.get(f"{BASE}/asset-listings/?group_by=colour")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "unknown_grouping"


def test_the_asset_listing_shows_impairment(admin_client, desk):
    from apps.fixedassets.services import impairment_service

    impairment_service.impair(
        asset=desk,
        recoverable_amount=Decimal("600"),
        reason="Flood damage",
        impairment_date=date(2026, 6, 30),
    )

    body = admin_client.get(f"{BASE}/asset-listings/").json()

    assert body["total_impairment"] == "400.0000"
    assert body["total_net_book_value"] == "600.0000"


def test_the_asset_listing_as_csv(admin_client, desk):
    response = admin_client.get(f"{BASE}/asset-listings/?export=csv")

    assert response.status_code == 200
    text = response.content.decode()
    assert "FA-0001" in text
    assert "SUBTOTAL" in text
    assert "TOTAL" in text


def test_a_teacher_cannot_read_the_asset_listing(teacher_client, desk):
    assert teacher_client.get(f"{BASE}/asset-listings/").status_code == 403


# --------------------------------------------------- ★ the impairment report


def test_the_impairment_report_endpoint(admin_client, desk):
    from apps.fixedassets.services import impairment_service

    impairment_service.impair(
        asset=desk,
        recoverable_amount=Decimal("600"),
        reason="Flood damage",
        impairment_date=date(2026, 6, 30),
    )

    response = admin_client.get(f"{BASE}/asset-impairments/")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["rows"][0]["loss"] == "400.0000"
    assert body["total_loss"] == "400.0000"


def test_recording_an_impairment(accountant_client, desk):
    """
    The accountant records it. Module 10 gave the accountant `fixedassets.*`
    FULL precisely so they can post a depreciation run and approve a disposal;
    writing an asset down belongs with those.
    """
    response = accountant_client.post(
        f"{BASE}/asset-impairments/",
        {
            "asset": desk.pk,
            "recoverable_amount": "600.00",
            "reason": "Flood damage to the staff room",
            "impairment_date": "2026-06-30",
        },
        format="json",
    )

    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["loss"] == "400.0000"
    assert body["journal_entry"] is not None


def test_writing_an_asset_up_is_refused_at_the_api(accountant_client, desk):
    response = accountant_client.post(
        f"{BASE}/asset-impairments/",
        {"asset": desk.pk, "recoverable_amount": "1500.00", "reason": "Wishful"},
        format="json",
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "not_an_impairment"


def test_impairing_an_asset_that_does_not_exist(accountant_client, chart, period):
    response = accountant_client.post(
        f"{BASE}/asset-impairments/",
        {"asset": 999999, "recoverable_amount": "1.00", "reason": "x"},
        format="json",
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "asset_not_found"


def test_the_school_administrator_cannot_write_an_asset_down(admin_client, desk):
    """
    ★ Writing an asset down recognises a loss and posts to the ledger, so it
    needs `approve` on `fixedassets.asset` — which the school administrator does
    not hold. They run the school; the accountant runs the books.

    Legacy had no such separation anywhere: `Fixedassetsreports.php` had **no
    permission check at all**, and `$impairements` was hardcoded to `0`.
    """
    response = admin_client.post(
        f"{BASE}/asset-impairments/",
        {"asset": desk.pk, "recoverable_amount": "600.00", "reason": "Damage"},
        format="json",
    )

    assert response.status_code == 403


def test_reading_the_impairment_report_does_not_need_approve(admin_client, desk):
    """Reading is not writing down. The administrator may look."""
    assert admin_client.get(f"{BASE}/asset-impairments/").status_code == 200


def test_a_teacher_cannot_read_impairments(teacher_client, desk):
    assert teacher_client.get(f"{BASE}/asset-impairments/").status_code == 403
