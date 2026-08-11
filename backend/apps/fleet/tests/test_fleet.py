"""
The fleet, and expenditure attributed to it.

Legacy's two MV-expense screens carried three defects; the first is the one that
matters, and it gets the first test.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.fleet.models import OdometerReading, Vehicle, VehicleStatus
from apps.fleet.services import fleet_service
from apps.fleet.services.fleet_service import FleetError
from apps.fleet.tests.conftest import post_expense

pytestmark = pytest.mark.django_db

FULL_YEAR = {"date_from": date(2026, 1, 1), "date_to": date(2026, 12, 31)}


# ---------------------------------------------------------- ★ the big defect


def test_all_vehicles_means_attributed_spend_only(bus, van, chart, department_centre):
    """
    ★ **The defect this module exists to fix.**

    Legacy's `mv_expense_history_TO_FROM()` and `mv_expense_report_TO_FROM()`
    both select from `cashbook` with **only a date range** — no `mv_expense`
    condition at all. Choosing "All vehicles" therefore reported the entire cash
    book as motor-vehicle expense.

    Here, unattributed spend and spend on a non-vehicle cost centre are both
    excluded.
    """
    post_expense(chart, amount="500", cost_centre=bus.cost_centre)
    post_expense(chart, amount="300", cost_centre=van.cost_centre)
    post_expense(chart, amount="9999", cost_centre=department_centre, narration="Lab kit")
    post_expense(chart, amount="7777", cost_centre=None, narration="General expense")

    summary = fleet_service.expense_summary(**FULL_YEAR)
    assert summary["total"] == Decimal("800.0000"), (
        "only the two vehicles' spend — not the department, not the untagged row"
    )
    assert {row["registration"] for row in summary["rows"]} == {"ABC1234", "XYZ7890"}


def test_a_vehicles_spend_is_only_its_own(bus, van, chart):
    post_expense(chart, amount="500", cost_centre=bus.cost_centre)
    post_expense(chart, amount="300", cost_centre=van.cost_centre)

    detail = fleet_service.expense_detail(vehicle=bus, **FULL_YEAR)
    assert detail["total"] == Decimal("500.0000")
    assert len(detail["rows"]) == 1


def test_spend_respects_the_date_window(bus, chart, db):
    from apps.finance.models import FiscalPeriod

    FiscalPeriod.objects.create(
        name="2027", start_date=date(2027, 1, 1), end_date=date(2027, 12, 31)
    )
    post_expense(chart, amount="500", cost_centre=bus.cost_centre, on=date(2026, 3, 1))
    post_expense(chart, amount="900", cost_centre=bus.cost_centre, on=date(2027, 3, 1))

    assert fleet_service.expense_summary(**FULL_YEAR)["total"] == Decimal("500.0000")


def test_a_recovery_reduces_the_net_spend(bus, chart):
    """A credit against the vehicle — an insurance recovery, say — nets off."""
    from apps.finance.services import posting_service

    post_expense(chart, amount="500", cost_centre=bus.cost_centre)
    posting_service.create_entry(
        entry_date=date(2026, 4, 1),
        narration="Insurance recovery",
        lines=[
            {"account": chart["1100"], "debit": Decimal("200")},
            {
                "account": chart["5400"],
                "credit": Decimal("200"),
                "cost_centre": bus.cost_centre,
            },
        ],
    )
    assert fleet_service.expense_summary(**FULL_YEAR)["total"] == Decimal("300.0000")


# ------------------------------------------------------------------ vehicles


def test_registering_a_vehicle_creates_its_cost_centre(bus):
    """
    BR-FLT-001. Creating them together means a vehicle can never exist without
    somewhere to book its costs.
    """
    from apps.finance.models import CostCentre

    assert bus.cost_centre is not None
    assert bus.cost_centre.kind == CostCentre.Kind.VEHICLE
    assert bus.cost_centre.code == "VEH-ABC1234"


def test_a_registration_is_normalised_and_unique(chart, period):
    fleet_service.register_vehicle(registration=" abc9999 ")
    assert Vehicle.objects.filter(registration="ABC9999").exists()

    with pytest.raises(FleetError) as exc:
        fleet_service.register_vehicle(registration="abc9999")
    assert exc.value.code == "duplicate_registration"


def test_a_vehicle_is_retired_not_deleted(bus, chart):
    """BR-FLT-004 — its cost centre still has ledger lines pointing at it."""
    post_expense(chart, amount="500", cost_centre=bus.cost_centre)
    fleet_service.retire_vehicle(vehicle=bus)

    bus.refresh_from_db()
    assert bus.status == VehicleStatus.DISPOSED
    assert not bus.cost_centre.is_active
    # The history survives.
    assert fleet_service.expense_detail(vehicle=bus, **FULL_YEAR)["total"] == Decimal(
        "500.0000"
    )


def test_a_vehicle_is_soft_deleted(bus):
    bus.delete()
    assert not Vehicle.objects.filter(pk=bus.pk).exists()
    assert Vehicle.all_objects.filter(pk=bus.pk).exists()


# ---------------------------------------------------------------- odometer


def test_recording_readings(bus):
    fleet_service.record_reading(vehicle=bus, read_on=date(2026, 1, 1), kilometres=10000)
    fleet_service.record_reading(vehicle=bus, read_on=date(2026, 12, 31), kilometres=35000)
    assert OdometerReading.objects.filter(vehicle=bus).count() == 2


def test_an_odometer_cannot_go_backwards(bus):
    """
    A falling odometer means a typo or a replaced instrument. Accepting it
    silently would corrupt every cost-per-kilometre figure after it.
    """
    fleet_service.record_reading(vehicle=bus, read_on=date(2026, 1, 1), kilometres=10000)
    with pytest.raises(FleetError) as exc:
        fleet_service.record_reading(
            vehicle=bus, read_on=date(2026, 6, 1), kilometres=9000
        )
    assert exc.value.code == "odometer_went_backwards"


def test_a_reading_cannot_exceed_a_later_one(bus):
    fleet_service.record_reading(vehicle=bus, read_on=date(2026, 12, 1), kilometres=20000)
    with pytest.raises(FleetError) as exc:
        fleet_service.record_reading(
            vehicle=bus, read_on=date(2026, 6, 1), kilometres=30000
        )
    assert exc.value.code == "odometer_went_backwards"


def test_distance_needs_two_readings(bus):
    """
    One reading says where the odometer stood, not how far the vehicle went.
    Returning zero would make cost per kilometre look infinite.
    """
    assert fleet_service.distance_travelled(vehicle=bus) is None

    fleet_service.record_reading(vehicle=bus, read_on=date(2026, 1, 1), kilometres=10000)
    assert fleet_service.distance_travelled(vehicle=bus) is None

    fleet_service.record_reading(vehicle=bus, read_on=date(2026, 12, 31), kilometres=35000)
    assert fleet_service.distance_travelled(vehicle=bus) == 25000


def test_cost_per_kilometre(bus, chart):
    """
    Something legacy could not answer at all: it could report what a vehicle
    cost, but never whether that was reasonable for the distance covered.
    """
    post_expense(chart, amount="5000", cost_centre=bus.cost_centre)
    fleet_service.record_reading(vehicle=bus, read_on=date(2026, 1, 1), kilometres=10000)
    fleet_service.record_reading(vehicle=bus, read_on=date(2026, 12, 31), kilometres=35000)

    summary = fleet_service.expense_summary(**FULL_YEAR)
    row = next(r for r in summary["rows"] if r["registration"] == "ABC1234")
    assert row["kilometres"] == 25000
    assert row["cost_per_km"] == Decimal("0.2000")


def test_cost_per_kilometre_is_none_without_readings(bus, chart):
    post_expense(chart, amount="5000", cost_centre=bus.cost_centre)
    summary = fleet_service.expense_summary(**FULL_YEAR)
    row = next(r for r in summary["rows"] if r["registration"] == "ABC1234")
    assert row["cost_per_km"] is None


# --------------------------------------------------- the ledger dimension


def test_the_dimension_is_general_not_vehicle_specific(department_centre, chart):
    """
    The point of the design: the same report serves departments and projects,
    so analysing spend by something new needs no new module.
    """
    from apps.finance.models import CostCentre
    from apps.finance.services import ledger_service

    post_expense(chart, amount="1200", cost_centre=department_centre)
    analysis = ledger_service.cost_centre_analysis(
        kind=CostCentre.Kind.DEPARTMENT, **FULL_YEAR
    )
    assert analysis["total_net"] == Decimal("1200.0000")
    assert analysis["rows"][0]["code"] == "DEPT-SCI"


def test_untagged_spend_belongs_to_no_cost_centre(chart, period):
    from apps.finance.services import ledger_service

    post_expense(chart, amount="4000", cost_centre=None)
    assert ledger_service.cost_centre_analysis(**FULL_YEAR)["rows"] == []


def test_a_reversal_removes_the_attribution_too(bus, chart):
    """
    Reversing must carry the dimension, or the cost centre would keep showing a
    charge the ledger no longer holds.
    """
    from apps.finance.services import posting_service

    entry = post_expense(chart, amount="500", cost_centre=bus.cost_centre)
    posting_service.reverse_entry(entry=entry)
    assert fleet_service.expense_summary(**FULL_YEAR)["total"] == Decimal("0.0000")


def test_a_supplier_invoice_can_be_attributed_to_a_vehicle(bus, chart, period):
    """
    This is legacy's `supplier_invoice.mv_expense` done properly — a key, not a
    vehicle-number string.
    """
    from apps.partners.services import invoicing_service, partner_service

    supplier = partner_service.create_partner(name="Garage", is_supplier=True)
    invoicing_service.create_invoice(
        partner=supplier,
        kind="purchase",
        invoice_date=date(2026, 3, 1),
        cost_centre=bus.cost_centre,
        lines=[{"description": "Service", "quantity": 1, "unit_price": Decimal("450")}],
    )
    assert fleet_service.expense_summary(**FULL_YEAR)["total"] == Decimal("450.0000")


def test_a_sales_invoice_does_not_count_as_vehicle_spend(bus, chart, period):
    """A hire-out is income against the vehicle, so it reduces net cost."""
    from apps.partners.services import invoicing_service, partner_service

    customer = partner_service.create_partner(name="Hirer", is_customer=True)
    invoicing_service.create_invoice(
        partner=customer,
        kind="sales",
        invoice_date=date(2026, 3, 1),
        cost_centre=bus.cost_centre,
        lines=[{"description": "Bus hire", "quantity": 1, "unit_price": Decimal("200")}],
    )
    assert fleet_service.expense_summary(**FULL_YEAR)["total"] == Decimal("-200.0000")
