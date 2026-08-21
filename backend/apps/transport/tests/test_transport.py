"""
Routes, buses and riders.

Legacy kept the rider on the learner, pinned them to a bus rather than a route,
and billed the fare through a parallel fee table with three float money columns.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.transport.models import TransportAllocation, TransportCharge
from apps.transport.services import transport_service
from apps.transport.services.transport_service import TransportError

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------- the fare


def test_the_fare_is_copied_at_allocation(rudo, majuru, year):
    """
    ★ BR-TRN-003. Legacy read `transport_route.fare` whenever it rendered the
    roll, so raising a fare silently restated what every existing rider owed.
    """
    allocation = transport_service.allocate(
        learner=rudo, route=majuru, academic_year=year
    )
    assert allocation.fare == Decimal("34.0000")

    majuru.fare = Decimal("50.00")
    majuru.save(update_fields=["fare"])
    allocation.refresh_from_db()

    assert allocation.fare == Decimal("34.0000"), "the rider keeps what was agreed"


def test_a_fare_can_be_agreed_per_rider(rudo, majuru, year):
    allocation = transport_service.allocate(
        learner=rudo, route=majuru, academic_year=year, fare=Decimal("20.00")
    )
    assert allocation.fare == Decimal("20.0000")


# ------------------------------------------------------------- allocation


def test_a_learner_rides_one_route(riding_rudo, rudo, chitungwiza, year):
    """BR-TRN-001."""
    with pytest.raises(TransportError) as exc:
        transport_service.allocate(
            learner=rudo, route=chitungwiza, academic_year=year
        )
    assert exc.value.code == "learner_already_riding"


def test_an_inactive_route_takes_nobody(rudo, majuru, year):
    majuru.is_active = False
    majuru.save(update_fields=["is_active"])
    with pytest.raises(TransportError) as exc:
        transport_service.allocate(learner=rudo, route=majuru, academic_year=year)
    assert exc.value.code == "route_inactive"


def test_ending_a_ride_keeps_the_record(riding_rudo):
    """
    ★ BR-TRN-002. Legacy overwrote `students.vehroute_id`, so having left a
    route and never having ridden one looked identical — both were `0`.
    """
    transport_service.end_ride(
        allocation=riding_rudo, ended_on=date(2026, 6, 30), reason="Moved house"
    )
    riding_rudo.refresh_from_db()

    assert riding_rudo.ended_on == date(2026, 6, 30)
    assert riding_rudo.end_reason == "Moved house"
    assert not riding_rudo.is_current
    assert riding_rudo.started_on == date(2026, 1, 12), "the start date is untouched"


def test_a_ride_cannot_end_twice(riding_rudo):
    transport_service.end_ride(allocation=riding_rudo, ended_on=date(2026, 6, 30))
    with pytest.raises(TransportError) as exc:
        transport_service.end_ride(allocation=riding_rudo)
    assert exc.value.code == "already_ended"


def test_a_ride_cannot_end_before_it_started(riding_rudo):
    with pytest.raises(TransportError) as exc:
        transport_service.end_ride(allocation=riding_rudo, ended_on=date(2026, 1, 1))
    assert exc.value.code == "ended_before_started"


def test_changing_route_keeps_the_old_ride(riding_rudo, rudo, chitungwiza, majuru):
    new = transport_service.change_route(
        learner=rudo, to_route=chitungwiza, moved_on=date(2026, 5, 1)
    )
    riding_rudo.refresh_from_db()

    assert riding_rudo.ended_on == date(2026, 5, 1)
    assert new.route_id == chitungwiza.pk
    assert new.fare == Decimal("28.5000"), "the new route's fare, copied"
    assert transport_service.current_allocations(route=majuru).count() == 0
    assert transport_service.current_allocations(route=chitungwiza).count() == 1


def test_a_learner_not_riding_cannot_change_route(rudo, chitungwiza):
    with pytest.raises(TransportError) as exc:
        transport_service.change_route(learner=rudo, to_route=chitungwiza)
    assert exc.value.code == "learner_not_riding"


def test_changing_to_the_same_route_is_refused(riding_rudo, rudo, majuru):
    with pytest.raises(TransportError) as exc:
        transport_service.change_route(learner=rudo, to_route=majuru)
    assert exc.value.code == "same_route"


# ------------------------------------------------------- ★ route, not bus


def test_moving_a_bus_does_not_move_the_riders(
    riding_rudo, majuru, chitungwiza, bus
):
    """
    ★ BR-TRN-004. Legacy's `students.vehroute_id` pointed at `vehicle_routes`,
    so moving a vehicle onto another route silently moved every learner
    assigned to it.
    """
    assignment = transport_service.assign_vehicle(
        route=majuru, vehicle=bus, effective_from=date(2026, 1, 5)
    )
    transport_service.release_vehicle(
        assignment=assignment, effective_to=date(2026, 3, 1)
    )
    transport_service.assign_vehicle(
        route=chitungwiza, vehicle=bus, effective_from=date(2026, 3, 1)
    )

    riding_rudo.refresh_from_db()
    assert riding_rudo.route_id == majuru.pk, "the rider stayed on their route"
    assert transport_service.current_allocations(route=majuru).count() == 1


def test_the_bus_count_is_counted(majuru, bus, second_bus):
    """
    ★ `transport_route.no_of_vehicle` was an int written on create and edit,
    never reconciled against `vehicle_routes`, and read only in the two
    controllers with no permission checks.
    """
    assert transport_service.current_vehicles(route=majuru).count() == 0
    transport_service.assign_vehicle(route=majuru, vehicle=bus)
    transport_service.assign_vehicle(route=majuru, vehicle=second_bus)
    assert transport_service.current_vehicles(route=majuru).count() == 2

    field_names = {f.name for f in majuru._meta.get_fields()}
    assert "no_of_vehicle" not in field_names


def test_a_bus_cannot_serve_a_route_twice(majuru, bus):
    transport_service.assign_vehicle(route=majuru, vehicle=bus)
    with pytest.raises(TransportError) as exc:
        transport_service.assign_vehicle(route=majuru, vehicle=bus)
    assert exc.value.code == "vehicle_already_on_route"


def test_releasing_a_bus_keeps_that_it_served(majuru, bus):
    """
    Legacy's `vehicle_routes` had no end date, so taking a bus off a route meant
    deleting the row — which erased that it had ever served it.
    """
    assignment = transport_service.assign_vehicle(
        route=majuru, vehicle=bus, effective_from=date(2026, 1, 5)
    )
    transport_service.release_vehicle(
        assignment=assignment, effective_to=date(2026, 6, 30)
    )
    assignment.refresh_from_db()

    assert assignment.effective_to == date(2026, 6, 30)
    assert not assignment.is_current
    assert assignment.effective_from == date(2026, 1, 5)
    assert transport_service.current_vehicles(route=majuru).count() == 0
    assert (
        transport_service.current_vehicles(
            route=majuru, as_of=date(2026, 3, 1)
        ).count()
        == 1
    )


def test_a_bus_cannot_be_released_twice(majuru, bus):
    assignment = transport_service.assign_vehicle(
        route=majuru, vehicle=bus, effective_from=date(2026, 1, 5)
    )
    transport_service.release_vehicle(
        assignment=assignment, effective_to=date(2026, 6, 30)
    )
    with pytest.raises(TransportError) as exc:
        transport_service.release_vehicle(assignment=assignment)
    assert exc.value.code == "already_released"


# ----------------------------------------------------------- ★ charging


def test_a_fare_lands_on_the_fee_invoice(
    riding_rudo, rudo_invoice, term1, chart, period
):
    """
    ★ BR-TRN-005. Legacy billed transport through `student_transport_fees` — a
    parallel fee table with `amount`, `amount_discount` and `amount_fine` all
    `float(10,2)` — that the fee ledger knew nothing about, so a learner had two
    balances and neither was complete.
    """
    assert rudo_invoice.total == Decimal("350.0000")

    charge = transport_service.charge_term(allocation=riding_rudo, term=term1)
    rudo_invoice.refresh_from_db()

    assert charge.amount == Decimal("34.0000")
    assert rudo_invoice.total == Decimal("384.0000"), "one invoice, one balance"
    assert charge.invoice_line.invoice_id == rudo_invoice.pk


def test_the_fare_posts_to_transport_income(
    riding_rudo, rudo_invoice, term1, chart, period, posting_on
):
    """The credit goes to 4400, so a fare is not buried in tuition income."""
    from apps.finance.services import ledger_service

    transport_service.charge_term(allocation=riding_rudo, term=term1)

    assert ledger_service.account_balance(chart["4400"])["balance"] == Decimal(
        "34.0000"
    )


def test_a_rider_is_charged_once_per_term(
    riding_rudo, rudo_invoice, term1, chart, period
):
    transport_service.charge_term(allocation=riding_rudo, term=term1)
    with pytest.raises(TransportError) as exc:
        transport_service.charge_term(allocation=riding_rudo, term=term1)
    assert exc.value.code == "already_charged"


def test_charging_without_an_invoice_is_refused(riding_rudo, term1, chart, period):
    """
    Raising fees is Billing's job. Transport adds a line to an invoice that
    exists; it does not invent one.
    """
    with pytest.raises(TransportError) as exc:
        transport_service.charge_term(allocation=riding_rudo, term=term1)
    assert exc.value.code == "no_invoice"


def test_a_zero_fare_is_not_charged(rudo, year, term1, db, seeded):
    from apps.transport.models import Route

    free = Route.objects.create(code="FREE", title="Staff shuttle", fare=Decimal("0"))
    allocation = transport_service.allocate(
        learner=rudo, route=free, academic_year=year
    )
    with pytest.raises(TransportError) as exc:
        transport_service.charge_term(allocation=allocation, term=term1)
    assert exc.value.code == "fare_not_positive"


def test_charging_a_route_reports_what_it_skipped(
    riding_rudo, rudo_invoice, tapiwa, majuru, year, term1, chart, period
):
    """A learner with no invoice yet should not block the other forty."""
    transport_service.allocate(learner=tapiwa, route=majuru, academic_year=year)

    result = transport_service.charge_route(route=majuru, term=term1)
    assert result["charged"] == 1
    assert len(result["skipped"]) == 1
    assert result["skipped"][0]["code"] == "no_invoice"
    assert result["skipped"][0]["learner"] == "Tapiwa Ncube"


def test_uncharged_riders(riding_rudo, rudo_invoice, tapiwa, majuru, year, term1, chart, period):
    transport_service.allocate(learner=tapiwa, route=majuru, academic_year=year)

    before = transport_service.uncharged_riders(term=term1)
    assert before["total_uncharged"] == 2

    transport_service.charge_term(allocation=riding_rudo, term=term1)
    after = transport_service.uncharged_riders(term=term1)
    assert after["total_uncharged"] == 1
    assert after["rows"][0]["name"] == "Tapiwa Ncube"


# ------------------------------------------------------------------ reports


def test_the_roll_lists_who_rides(riding_rudo, majuru, bus):
    transport_service.assign_vehicle(route=majuru, vehicle=bus)

    result = transport_service.transport_roll(route=majuru)
    assert result["total_riders"] == 1
    assert result["rows"][0]["admission_no"] == "ADM00701"
    assert result["rows"][0]["pickup_point"] == "Majuru shops"
    assert result["rows"][0]["vehicles"] == "ABC 1234"
    assert result["total_fare"] == Decimal("34.0000")


def test_the_roll_drops_a_learner_who_stopped(riding_rudo, majuru):
    transport_service.end_ride(allocation=riding_rudo, ended_on=date(2026, 6, 30))
    assert transport_service.transport_roll(route=majuru)["total_riders"] == 0


def test_who_rode_on_a_date(riding_rudo, rudo, majuru, chitungwiza):
    transport_service.change_route(
        learner=rudo, to_route=chitungwiza, moved_on=date(2026, 5, 1)
    )
    assert (
        transport_service.transport_roll(route=majuru, as_of=date(2026, 3, 1))[
            "total_riders"
        ]
        == 1
    )
    assert (
        transport_service.transport_roll(route=majuru, as_of=date(2026, 6, 1))[
            "total_riders"
        ]
        == 0
    )


def test_the_route_summary(riding_rudo, majuru, chitungwiza, bus):
    transport_service.assign_vehicle(route=majuru, vehicle=bus)

    result = transport_service.route_summary()
    row = next(r for r in result["rows"] if r["code"] == "MAJ1")

    assert row["riders"] == 1
    assert row["vehicles"] == 1
    assert row["fare_total"] == Decimal("34.0000")
    assert result["total_riders"] == 1


def test_a_learner_keeps_a_route_history(riding_rudo, rudo, chitungwiza):
    """
    ★ Impossible in legacy: `students.vehroute_id` held one value and was
    overwritten each time it changed.
    """
    transport_service.change_route(
        learner=rudo, to_route=chitungwiza, moved_on=date(2026, 5, 1)
    )
    result = transport_service.learner_history(learner=rudo)

    assert len(result["rows"]) == 2
    assert result["rows"][0]["route"] == "Majuru 1"
    assert result["rows"][0]["ended_on"] == date(2026, 5, 1)
    assert result["rows"][0]["is_current"] is False
    assert result["rows"][1]["route"] == "Chitungwiza 1"
    assert result["rows"][1]["is_current"] is True


def test_the_history_shows_which_terms_were_charged(
    riding_rudo, rudo, rudo_invoice, term1, chart, period
):
    transport_service.charge_term(allocation=riding_rudo, term=term1)
    result = transport_service.learner_history(learner=rudo)
    assert result["rows"][0]["terms_charged"] == ["Term 1"]
