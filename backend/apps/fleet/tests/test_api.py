"""API tests — routes, permissions, money-as-string, exports."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.fleet.tests.conftest import post_expense

pytestmark = pytest.mark.django_db

WINDOW = {"date_from": "2026-01-01", "date_to": "2026-12-31"}


# ------------------------------------------------------------------ vehicles


def test_register_a_vehicle(accountant_client, chart, period):
    r = accountant_client.post(
        reverse("v1:fleet:vehicle-list"),
        {"registration": "bus001", "make": "Toyota", "model": "Hiace", "capacity": 14},
        format="json",
    )
    assert r.status_code == 201
    assert r.data["registration"] == "BUS001"
    assert r.data["cost_centre_code"] == "VEH-BUS001"


def test_a_duplicate_registration_is_a_409(accountant_client, bus):
    r = accountant_client.post(
        reverse("v1:fleet:vehicle-list"),
        {"registration": "abc1234"},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "duplicate_registration"


def test_a_cost_centre_cannot_be_reassigned_through_the_api(accountant_client, bus, van):
    """It is created with the vehicle and is what makes spend attributable."""
    r = accountant_client.patch(
        reverse("v1:fleet:vehicle-detail", args=[bus.pk]),
        {"cost_centre": van.cost_centre_id},
        format="json",
    )
    assert r.status_code == 200
    bus.refresh_from_db()
    assert bus.cost_centre_id != van.cost_centre_id


def test_retire_a_vehicle(accountant_client, bus):
    r = accountant_client.post(
        reverse("v1:fleet:vehicle-retire", args=[bus.pk]),
        {"status": "off_road"},
        format="json",
    )
    assert r.status_code == 200 and r.data["status"] == "off_road"


# ------------------------------------------------------------------ odometer


def test_record_a_reading(accountant_client, bus):
    r = accountant_client.post(
        reverse("v1:fleet:reading-list"),
        {"vehicle": bus.pk, "read_on": "2026-01-01", "kilometres": 12000},
        format="json",
    )
    assert r.status_code == 201


def test_a_backwards_reading_is_a_409(accountant_client, bus):
    accountant_client.post(
        reverse("v1:fleet:reading-list"),
        {"vehicle": bus.pk, "read_on": "2026-01-01", "kilometres": 12000},
        format="json",
    )
    r = accountant_client.post(
        reverse("v1:fleet:reading-list"),
        {"vehicle": bus.pk, "read_on": "2026-06-01", "kilometres": 9000},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "odometer_went_backwards"


# ------------------------------------------------------------------ expenses


def test_vehicle_expense_summary(accountant_client, bus, van, chart, department_centre):
    """The "All" case — attributed vehicle spend only."""
    post_expense(chart, amount="500", cost_centre=bus.cost_centre)
    post_expense(chart, amount="300", cost_centre=van.cost_centre)
    post_expense(chart, amount="9999", cost_centre=department_centre)
    post_expense(chart, amount="7777", cost_centre=None)

    r = accountant_client.get(reverse("v1:fleet:expenses"), WINDOW)
    assert r.status_code == 200
    assert r.data["total"] == "800.0000"
    assert isinstance(r.data["total"], str), "API_CONVENTIONS §8"


def test_vehicle_expense_summary_for_one_vehicle(accountant_client, bus, van, chart):
    post_expense(chart, amount="500", cost_centre=bus.cost_centre)
    post_expense(chart, amount="300", cost_centre=van.cost_centre)

    r = accountant_client.get(
        reverse("v1:fleet:expenses"), {**WINDOW, "vehicle": bus.pk}
    )
    assert r.data["total"] == "500.0000"
    assert len(r.data["rows"]) == 1


def test_an_unknown_vehicle_is_a_404(accountant_client, chart, period):
    r = accountant_client.get(reverse("v1:fleet:expenses"), {"vehicle": 999999})
    assert r.status_code == 404


def test_vehicle_expense_detail(accountant_client, bus, chart):
    post_expense(chart, amount="500", cost_centre=bus.cost_centre, narration="Fuel")
    r = accountant_client.get(
        reverse("v1:fleet:vehicle-expenses", args=[bus.pk]), WINDOW
    )
    assert r.status_code == 200
    assert r.data["total"] == "500.0000"
    assert r.data["rows"][0]["narration"] == "Fuel"


def test_expense_csv_export(accountant_client, bus, chart):
    post_expense(chart, amount="500", cost_centre=bus.cost_centre)
    r = accountant_client.get(reverse("v1:fleet:expenses"), {**WINDOW, "export": "csv"})
    assert r.status_code == 200 and r["Content-Type"] == "text/csv"
    assert "TOTAL" in r.content.decode()


def test_a_malformed_date_is_a_400(accountant_client, chart, period):
    r = accountant_client.get(reverse("v1:fleet:expenses"), {"date_from": "01-03-2026"})
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_date"


# ------------------------------------------------------------ cost centres


def test_cost_centre_analysis(accountant_client, bus, chart, department_centre):
    post_expense(chart, amount="500", cost_centre=bus.cost_centre)
    post_expense(chart, amount="1200", cost_centre=department_centre)

    r = accountant_client.get(reverse("v1:fleet:analysis"), WINDOW)
    assert r.status_code == 200
    assert r.data["total_net"] == "1700.0000"
    assert len(r.data["rows"]) == 2


def test_cost_centre_analysis_filtered_by_kind(
    accountant_client, bus, chart, department_centre
):
    """
    The general report. Analysing by department needs no new module — the point
    of putting the dimension on the ledger rather than building a fourth table.
    """
    post_expense(chart, amount="500", cost_centre=bus.cost_centre)
    post_expense(chart, amount="1200", cost_centre=department_centre)

    r = accountant_client.get(
        reverse("v1:fleet:analysis"), {**WINDOW, "kind": "department"}
    )
    assert r.data["total_net"] == "1200.0000"
    assert r.data["rows"][0]["code"] == "DEPT-SCI"


def test_an_invalid_kind_is_a_400(accountant_client, chart, period):
    r = accountant_client.get(reverse("v1:fleet:analysis"), {"kind": "nonsense"})
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_kind"


def test_a_vehicle_cost_centre_cannot_be_deleted(accountant_client, bus):
    r = accountant_client.delete(
        reverse("v1:fleet:cost-centre-detail", args=[bus.cost_centre_id])
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "vehicle_cost_centre"


def test_a_cost_centre_with_postings_cannot_be_deleted(
    accountant_client, chart, department_centre
):
    post_expense(chart, amount="100", cost_centre=department_centre)
    r = accountant_client.delete(
        reverse("v1:fleet:cost-centre-detail", args=[department_centre.pk])
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "cost_centre_in_use"


def test_an_unused_cost_centre_can_be_deleted(accountant_client, department_centre):
    r = accountant_client.delete(
        reverse("v1:fleet:cost-centre-detail", args=[department_centre.pk])
    )
    assert r.status_code == 204


def test_cost_centre_analysis_csv_export(accountant_client, bus, chart):
    post_expense(chart, amount="500", cost_centre=bus.cost_centre)
    r = accountant_client.get(reverse("v1:fleet:analysis"), {**WINDOW, "export": "csv"})
    assert r.status_code == 200 and r["Content-Type"] == "text/csv"


# --------------------------------------------------------------- permissions


def test_a_teacher_sees_no_fleet_data(teacher_client, bus):
    """
    MKS gated `MV_expenses.php` on `hasPrivilege('class', …)` — the Academics
    class permission.
    """
    for name in ["vehicle-list", "reading-list", "cost-centre-list"]:
        assert teacher_client.get(reverse(f"v1:fleet:{name}")).status_code == 403
    assert teacher_client.get(reverse("v1:fleet:expenses")).status_code == 403
    assert teacher_client.get(reverse("v1:fleet:analysis")).status_code == 403


def test_an_accountant_has_full_fleet_access(accountant_client, bus, chart):
    post_expense(chart, amount="100", cost_centre=bus.cost_centre)
    assert accountant_client.get(reverse("v1:fleet:expenses")).status_code == 200
    assert accountant_client.get(reverse("v1:fleet:analysis")).status_code == 200
