"""API tests — routes, permissions, money-as-string, exports."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.transport.services import transport_service

pytestmark = pytest.mark.django_db


# ----------------------------------------------------------------- routes


def test_list_routes(admin_client, majuru, riding_rudo, bus):
    transport_service.assign_vehicle(route=majuru, vehicle=bus)
    r = admin_client.get(reverse("v1:transport:route-list"))
    assert r.status_code == 200
    row = next(x for x in r.data["results"] if x["code"] == "MAJ1")
    assert row["rider_count"] == 1
    assert row["vehicle_count"] == 1, "counted, not a stored no_of_vehicle"
    assert isinstance(row["fare"], str), "API_CONVENTIONS §8"


def test_create_a_route(admin_client):
    r = admin_client.post(
        reverse("v1:transport:route-list"),
        {"code": "NEW1", "title": "New Route", "fare": "45.75", "distance_km": 12},
        format="json",
    )
    assert r.status_code == 201
    assert r.data["fare"] == "45.7500", "cents survive, unlike float(10,2)"
    assert r.data["is_active"] is True, "a route is born active, not 'no'"


def test_a_route_in_use_cannot_be_deleted(admin_client, majuru, riding_rudo):
    r = admin_client.delete(reverse("v1:transport:route-detail", args=[majuru.pk]))
    assert r.status_code == 409
    assert r.data["error"]["code"] == "route_in_use"


def test_routes_can_be_searched(admin_client, majuru, chitungwiza):
    r = admin_client.get(reverse("v1:transport:route-list"), {"search": "Majuru"})
    assert r.data["count"] == 1


# ------------------------------------------------------------ assignments


def test_assign_a_bus_to_a_route(admin_client, majuru, bus):
    r = admin_client.post(
        reverse("v1:transport:assignment-list"),
        {"route": majuru.pk, "vehicle": bus.pk, "effective_from": "2026-01-05"},
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["registration"] == "ABC 1234"
    assert r.data["is_current"] is True


def test_assigning_the_same_bus_twice_is_a_conflict(admin_client, majuru, bus):
    transport_service.assign_vehicle(route=majuru, vehicle=bus)
    r = admin_client.post(
        reverse("v1:transport:assignment-list"),
        {"route": majuru.pk, "vehicle": bus.pk},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "vehicle_already_on_route"


def test_release_a_bus(admin_client, majuru, bus):
    """
    ★ `admin/Vehroute.php` has one permission check across four methods —
    `edit($id)` and `delete($id)` have none.
    """
    assignment = transport_service.assign_vehicle(
        route=majuru, vehicle=bus, effective_from=date(2026, 1, 5)
    )
    r = admin_client.post(
        reverse("v1:transport:assignment-release", args=[assignment.pk]),
        {"effective_to": "2026-06-30"},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["effective_to"] == "2026-06-30"
    assert r.data["effective_from"] == "2026-01-05", "the start is untouched"


def test_assignments_filter_to_current(admin_client, majuru, bus):
    assignment = transport_service.assign_vehicle(
        route=majuru, vehicle=bus, effective_from=date(2026, 1, 5)
    )
    r = admin_client.get(
        reverse("v1:transport:assignment-list"), {"current": "true"}
    )
    assert r.data["count"] == 1

    transport_service.release_vehicle(
        assignment=assignment, effective_to=date(2026, 6, 30)
    )
    r = admin_client.get(
        reverse("v1:transport:assignment-list"), {"current": "true"}
    )
    assert r.data["count"] == 0


# ------------------------------------------------------------ allocations


def test_allocate_a_learner_to_a_route(admin_client, rudo, majuru, year):
    r = admin_client.post(
        reverse("v1:transport:allocation-list"),
        {
            "learner": rudo.pk,
            "route": majuru.pk,
            "academic_year": year.pk,
            "started_on": "2026-01-12",
            "pickup_point": "Majuru shops",
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["fare"] == "34.0000", "copied from the route"
    assert r.data["is_current"] is True
    assert r.data["ended_on"] is None


def test_a_second_route_is_a_conflict(admin_client, riding_rudo, rudo, chitungwiza, year):
    r = admin_client.post(
        reverse("v1:transport:allocation-list"),
        {"learner": rudo.pk, "route": chitungwiza.pk, "academic_year": year.pk},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "learner_already_riding"


def test_end_a_ride(admin_client, riding_rudo):
    r = admin_client.post(
        reverse("v1:transport:allocation-end-ride", args=[riding_rudo.pk]),
        {"ended_on": "2026-06-30", "reason": "Moved house"},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["ended_on"] == "2026-06-30"
    assert r.data["is_current"] is False
    assert r.data["started_on"] == "2026-01-12"


def test_change_route(admin_client, riding_rudo, rudo, chitungwiza):
    r = admin_client.post(
        reverse("v1:transport:allocation-change-route"),
        {"learner": rudo.pk, "to_route": chitungwiza.pk, "moved_on": "2026-05-01"},
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["route_title"] == "Chitungwiza 1"

    riding_rudo.refresh_from_db()
    assert riding_rudo.ended_on == date(2026, 5, 1)


def test_an_allocation_cannot_be_edited(admin_client, riding_rudo):
    """Ending and changing route are the only ways it changes."""
    r = admin_client.put(
        reverse("v1:transport:allocation-detail", args=[riding_rudo.pk]),
        {"fare": "999.00"},
        format="json",
    )
    assert r.status_code == 405


def test_allocations_filter_to_current(admin_client, riding_rudo):
    r = admin_client.get(
        reverse("v1:transport:allocation-list"), {"current": "true"}
    )
    assert r.data["count"] == 1

    transport_service.end_ride(allocation=riding_rudo, ended_on=date(2026, 6, 30))
    r = admin_client.get(
        reverse("v1:transport:allocation-list"), {"current": "false"}
    )
    assert r.data["count"] == 1


# -------------------------------------------------------------- charging


def test_charge_a_term_onto_the_invoice(
    accountant_client, riding_rudo, rudo_invoice, term1, chart, period
):
    """★ The fare lands on the learner's fee invoice, not a parallel fee table."""
    r = accountant_client.post(
        reverse("v1:transport:allocation-charge", args=[riding_rudo.pk]),
        {"term": term1.pk},
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["amount"] == "34.0000"
    assert r.data["invoice_number"] == rudo_invoice.number

    rudo_invoice.refresh_from_db()
    assert rudo_invoice.total == Decimal("384.0000")


def test_charging_twice_is_a_conflict(
    accountant_client, riding_rudo, rudo_invoice, term1, chart, period
):
    transport_service.charge_term(allocation=riding_rudo, term=term1)
    r = accountant_client.post(
        reverse("v1:transport:allocation-charge", args=[riding_rudo.pk]),
        {"term": term1.pk},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "already_charged"


def test_charging_without_an_invoice_is_a_conflict(
    accountant_client, riding_rudo, term1, chart, period
):
    r = accountant_client.post(
        reverse("v1:transport:allocation-charge", args=[riding_rudo.pk]),
        {"term": term1.pk},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "no_invoice"


def test_charge_a_whole_route(
    accountant_client, riding_rudo, rudo_invoice, tapiwa, majuru, year, term1,
    chart, period,
):
    transport_service.allocate(learner=tapiwa, route=majuru, academic_year=year)
    r = accountant_client.post(
        reverse("v1:transport:allocation-charge-route"),
        {"route": majuru.pk, "term": term1.pk},
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["charged"] == 1
    assert len(r.data["skipped"]) == 1


# ------------------------------------------------------------------ reports


def test_the_transport_roll(admin_client, riding_rudo, majuru, bus):
    transport_service.assign_vehicle(route=majuru, vehicle=bus)
    r = admin_client.get(reverse("v1:transport:roll"))
    assert r.status_code == 200
    assert r.data["total_riders"] == 1
    assert r.data["rows"][0]["name"] == "Rudo Chikafu"
    assert r.data["rows"][0]["vehicles"] == "ABC 1234"
    assert isinstance(r.data["rows"][0]["fare"], str), "API_CONVENTIONS §8"


def test_the_roll_exports(admin_client, riding_rudo):
    r = admin_client.get(reverse("v1:transport:roll"), {"export": "csv"})
    assert r.status_code == 200
    assert r["Content-Type"] == "text/csv"
    body = r.content.decode()
    assert "ADM00701" in body and "TOTAL" in body


def test_the_route_summary(admin_client, riding_rudo, majuru):
    r = admin_client.get(reverse("v1:transport:summary"))
    assert r.status_code == 200
    row = next(x for x in r.data["rows"] if x["code"] == "MAJ1")
    assert row["riders"] == 1
    assert row["fare_total"] == "34.0000"


def test_the_summary_exports(admin_client, riding_rudo):
    r = admin_client.get(reverse("v1:transport:summary"), {"export": "csv"})
    assert r.status_code == 200
    assert "TOTAL" in r.content.decode()


def test_uncharged_riders_needs_a_term(admin_client):
    r = admin_client.get(reverse("v1:transport:uncharged"))
    assert r.status_code == 400
    assert r.data["error"]["code"] == "term_required"


def test_uncharged_riders(admin_client, riding_rudo, term1):
    r = admin_client.get(reverse("v1:transport:uncharged"), {"term": term1.pk})
    assert r.status_code == 200
    assert r.data["total_uncharged"] == 1
    assert r.data["total_fare"] == "34.0000"


def test_learner_history(admin_client, riding_rudo, rudo, chitungwiza):
    transport_service.change_route(
        learner=rudo, to_route=chitungwiza, moved_on=date(2026, 5, 1)
    )
    r = admin_client.get(reverse("v1:transport:history"), {"learner": rudo.pk})
    assert r.status_code == 200
    assert len(r.data["rows"]) == 2


def test_a_bad_date_is_a_400(admin_client):
    r = admin_client.get(reverse("v1:transport:roll"), {"as_of": "not-a-date"})
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_date"


# -------------------------------------------------------------- permissions


def test_a_teacher_sees_the_roll_only_for_their_own_classes(
    teacher_client, teacher_user, riding_rudo, rudo, rudo_enrolment, grade4, year
):
    """
    ★ **The defect this module exists to fix.**

    `studenttransportdetails()` and `printTransportReport()` have no permission
    check, and the class-teacher narrowing beside them is commented out while
    `$carray` is still built from every class — so any admin-area user saw every
    rider, both parents' phone numbers, and the driver's contact.
    """
    from apps.academics.models import ClassTeacher

    r = teacher_client.get(reverse("v1:transport:roll"), {"mine": "true"})
    assert r.status_code == 200, "the grant works"
    assert r.data["total_riders"] == 0

    ClassTeacher.objects.create(
        teacher=teacher_user, class_section=grade4, academic_year=year
    )
    r = teacher_client.get(reverse("v1:transport:roll"), {"mine": "true"})
    assert r.data["total_riders"] == 1


def test_a_teacher_cannot_touch_routes_or_allocations(teacher_client, majuru):
    """
    ★ `user/Route.php` and `parent/Route.php` have zero permission checks across
    three methods each.
    """
    assert teacher_client.get(reverse("v1:transport:route-list")).status_code == 403
    assert (
        teacher_client.get(reverse("v1:transport:allocation-list")).status_code == 403
    )
    assert (
        teacher_client.get(reverse("v1:transport:assignment-list")).status_code == 403
    )


def test_charging_needs_approve_not_merely_change(db, seeded, riding_rudo, term1):
    """
    Charging raises money onto a learner's invoice and posts it to the ledger,
    so it is an `approve` action. A grant of view/add/change is not enough.
    """
    from rest_framework.test import APIClient

    from apps.accounts.models import (
        PermissionModule,
        Role,
        RolePermission,
        User,
    )

    role = Role.objects.create(code="route-clerk", name="Route Clerk")
    RolePermission.objects.create(
        role=role,
        module=PermissionModule.objects.get(code="transport.allocation"),
        can_view=True,
        can_add=True,
        can_change=True,
        can_approve=False,
    )
    user = User.objects.create_user(username="trn-clk", password="x")
    user.roles.add(role)
    client = APIClient()
    client.force_authenticate(user=user)

    # They can see and allocate...
    assert client.get(reverse("v1:transport:allocation-list")).status_code == 200
    # ...but not turn a fare into money owed.
    r = client.post(
        reverse("v1:transport:allocation-charge", args=[riding_rudo.pk]),
        {"term": term1.pk},
        format="json",
    )
    assert r.status_code == 403


def test_a_librarian_is_locked_out(librarian_client):
    """`HasModulePermission` fails closed — no transport grant, no roll."""
    assert librarian_client.get(reverse("v1:transport:roll")).status_code == 403
    assert librarian_client.get(reverse("v1:transport:summary")).status_code == 403


def test_anonymous_is_rejected():
    from rest_framework.test import APIClient

    client = APIClient()
    assert client.get(reverse("v1:transport:route-list")).status_code in (401, 403)
    assert client.get(reverse("v1:transport:roll")).status_code in (401, 403)
