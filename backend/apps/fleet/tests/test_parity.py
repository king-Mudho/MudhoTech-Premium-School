"""
Functional parity — MV Expenses.

The Blueprint listed this as roadmap module 12 with its own permission code
under Customers & Suppliers, flagged "confirm actual meaning/scope before
building". Confirmed: there is **no `mv_expenses` table**. It is a `varchar(100)`
tag on `cashbook` and `supplier_invoice` plus two report screens.

These tests encode the corrected design — a ledger dimension — and the three
defects in those screens.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.finance.models import CostCentre, JournalLine
from apps.fleet.models import OdometerReading, Vehicle
from apps.fleet.services import fleet_service
from apps.fleet.tests.conftest import post_expense

pytestmark = pytest.mark.django_db

FULL_YEAR = {"date_from": date(2026, 1, 1), "date_to": date(2026, 12, 31)}


# ------------------------------------------------------ ★ the three defects


def test_parity_all_vehicles_does_not_return_the_whole_cash_book(
    bus, van, chart, department_centre
):
    """
    ★ **Deprecate** MKS — the defect with real reporting consequences.

    Both `mv_expense_history_TO_FROM($from, $to)` and
    `mv_expense_report_TO_FROM($from, $to)` do:

        $this->db->from('cashbook');
        $this->db->where('date >= ', $from);
        $this->db->where('date <= ', $to);

    **No `mv_expense` condition at all.** Selecting "All vehicles" reported the
    entire cash book as motor-vehicle expense.
    """
    post_expense(chart, amount="500", cost_centre=bus.cost_centre)
    post_expense(chart, amount="300", cost_centre=van.cost_centre)
    post_expense(chart, amount="50000", cost_centre=None, narration="Salaries")
    post_expense(chart, amount="9999", cost_centre=department_centre)

    summary = fleet_service.expense_summary(**FULL_YEAR)
    assert summary["total"] == Decimal("800.0000")
    assert summary["total"] != Decimal("60799.0000"), "the legacy answer"


def test_parity_the_account_filter_filters_on_the_account(bus, chart):
    """
    **Deprecate** MKS. `mv_expense_report()` calls
    `mv_expense_report_search($gl_account, $from, $to)`, and the model does
    `WHERE mv_expense = $gl_account` — the **GL-account filter applied to the
    vehicle column**. It matched nothing unless an account name happened to
    equal a vehicle number.

    Here the two are different fields on the line, and each filters itself.
    """
    from apps.finance.services import ledger_service

    post_expense(chart, amount="500", cost_centre=bus.cost_centre, expense_code="5400")
    post_expense(chart, amount="200", cost_centre=bus.cost_centre, expense_code="5300")

    detail = ledger_service.cost_centre_detail(
        cost_centre=bus.cost_centre, **FULL_YEAR
    )
    codes = {row["account_code"] for row in detail["rows"]}
    assert codes == {"5400", "5300"}
    assert detail["total"] == Decimal("700.0000")


def test_parity_dates_are_compared_as_dates_not_strings(bus, chart, db):
    """
    **Deprecate** MKS. `cashbook.date` is `varchar(20)` and the report does
    `WHERE date >= '...'` — a lexical string comparison, wrong for any format
    that is not ISO, and legacy writes several.
    """
    from apps.finance.models import FiscalPeriod

    FiscalPeriod.objects.create(
        name="2025", start_date=date(2025, 1, 1), end_date=date(2025, 12, 31)
    )
    assert JournalLine._meta.get_field("entry").related_model._meta.get_field(
        "entry_date"
    ).get_internal_type() == "DateField"

    post_expense(chart, amount="100", cost_centre=bus.cost_centre, on=date(2025, 12, 31))
    post_expense(chart, amount="200", cost_centre=bus.cost_centre, on=date(2026, 1, 1))

    assert fleet_service.expense_summary(**FULL_YEAR)["total"] == Decimal("200.0000")


# ------------------------------------------------- ★ the Blueprint correction


def test_parity_attribution_is_a_ledger_dimension_not_a_bespoke_table():
    """
    ★ **Blueprint correction.** "MV Expenses" was listed as its own module with
    its own permission under Customers & Suppliers. It is a report over a tag.

    Building it as an entity would have reproduced the mistake at higher cost:
    the next request — analyse spend by department, project or building — would
    need a fourth bespoke table and a fifth bespoke report. The attribution is
    therefore a dimension on the journal line, and a vehicle is one kind of cost
    centre.
    """
    assert JournalLine._meta.get_field("cost_centre").many_to_one
    kinds = {choice[0] for choice in CostCentre.Kind.choices}
    assert {"vehicle", "department", "project", "location"} <= kinds


def test_parity_the_same_report_serves_any_dimension(bus, chart, department_centre):
    from apps.finance.services import ledger_service

    post_expense(chart, amount="500", cost_centre=bus.cost_centre)
    post_expense(chart, amount="1200", cost_centre=department_centre)

    vehicles = ledger_service.cost_centre_analysis(kind="vehicle", **FULL_YEAR)
    departments = ledger_service.cost_centre_analysis(kind="department", **FULL_YEAR)
    assert vehicles["total_net"] == Decimal("500.0000")
    assert departments["total_net"] == Decimal("1200.0000")


def test_parity_attribution_is_optional(chart, period):
    """
    Most postings belong to no cost centre, and forcing one would be worse than
    having none — it would push operators into picking an arbitrary value, which
    is how legacy's tag ended up unreliable.
    """
    from apps.finance.services import ledger_service

    post_expense(chart, amount="4000", cost_centre=None)
    assert ledger_service.trial_balance()["balanced"]
    assert ledger_service.cost_centre_analysis(**FULL_YEAR)["rows"] == []


# -------------------------------------------------------------------- keys


def test_parity_a_vehicle_is_referenced_by_key_not_by_number_string(bus, chart):
    """
    **Deprecate** MKS. `cashbook.mv_expense varchar(100)` held the **vehicle
    number**, so renumbering a vehicle detached its entire expense history.
    """
    post_expense(chart, amount="500", cost_centre=bus.cost_centre)

    bus.registration = "NEW9999"
    bus.save()

    # The history follows the vehicle, because the link is a key.
    assert fleet_service.expense_detail(vehicle=bus, **FULL_YEAR)["total"] == Decimal(
        "500.0000"
    )


def test_parity_a_supplier_invoice_attributes_by_key(bus, chart, period):
    """
    **Deprecate** MKS. `supplier_invoice.mv_expense varchar(100)` was the same
    name string on the purchase side.
    """
    from apps.partners.models import PartnerInvoice

    assert PartnerInvoice._meta.get_field("cost_centre").many_to_one


def test_parity_a_vehicles_fields_are_typed(bus):
    """
    **Improve** on MKS. `vehicles.manufacture_year varchar(4)` and
    `driver_name varchar(50)` — a year as text and a person as a name string.
    """
    assert Vehicle._meta.get_field("manufacture_year").get_internal_type() == (
        "PositiveSmallIntegerField"
    )
    assert Vehicle._meta.get_field("driver").many_to_one


# -------------------------------------------------------------- permissions


def test_parity_the_fleet_has_its_own_permissions(seeded):
    """
    **Deprecate** MKS. `MV_expenses.php` gates every method on
    `hasPrivilege('class', …)` — the Academics class permission.

    Also a Blueprint deviation: the Blueprint filed `partners.mv_expense` under
    Customers & Suppliers. Vehicle spend is not a partner concern, so it has its
    own group. Borrowing a neighbouring permission is exactly the defect this
    rebuild exists to remove.
    """
    from apps.accounts.models import PermissionModule, Role

    for code in (
        "fleet.vehicle",
        "fleet.expense",
        "costing.cost_centre",
        "costing.analysis",
    ):
        assert PermissionModule.objects.filter(code=code, is_active=True).exists()

    assert not PermissionModule.objects.filter(code="partners.mv_expense").exists()

    teacher = Role.objects.get(code="teacher")
    assert not teacher.permissions.filter(module__code__startswith="fleet.").exists()
    assert not teacher.permissions.filter(module__code__startswith="costing.").exists()


# ------------------------------------------------------ beyond legacy's reach


def test_parity_cost_per_kilometre_is_answerable(bus, chart):
    """
    Legacy could report what a vehicle cost but never whether that was
    reasonable for the distance it covered — there were no readings to divide by.
    """
    post_expense(chart, amount="5000", cost_centre=bus.cost_centre)
    fleet_service.record_reading(vehicle=bus, read_on=date(2026, 1, 1), kilometres=10000)
    fleet_service.record_reading(vehicle=bus, read_on=date(2026, 12, 31), kilometres=35000)

    row = next(
        r
        for r in fleet_service.expense_summary(**FULL_YEAR)["rows"]
        if r["registration"] == "ABC1234"
    )
    assert row["cost_per_km"] == Decimal("0.2000")
    assert OdometerReading.objects.filter(vehicle=bus).count() == 2
