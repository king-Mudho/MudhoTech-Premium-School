"""
Functional parity — Transport.

The defining defect is that the transport roll *is* the hostel roll: the same
method, copy-pasted between modules, carrying its missing permission check and
its commented-out narrowing across with it.
"""

from datetime import date
from decimal import Decimal

import pytest
from django.db import connection
from django.urls import reverse

from apps.transport.models import Route, TransportAllocation, VehicleAssignment
from apps.transport.services import transport_service
from apps.transport.services.transport_service import TransportError

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------- ★ the roll


def test_parity_the_transport_roll_needs_a_permission(librarian_client, admin_client):
    """
    ★ **Deprecate** MKS.

    `studenttransportdetails()` and `printTransportReport()` are the only two
    methods in `admin/Route.php` **without a `hasPrivilege` call**. The first
    still opens with

        $data['title'] = 'Student Hostel Details';

    because it is `admin/Hostelroom.php`'s method copy-pasted, and it selects
    **more** than the original did:

        students.father_name, students.mother_name,
        students.father_phone, students.mother_phone, students.mobileno,
        vehicles.driver_name, vehicles.driver_contact

    Every child on a bus, both parents' names and phone numbers, the child's own
    mobile, and the driver's contact — behind nothing.
    """
    assert librarian_client.get(reverse("v1:transport:roll")).status_code == 403
    assert admin_client.get(reverse("v1:transport:roll")).status_code == 200


def test_parity_the_class_teacher_narrowing_is_applied(
    teacher_client, teacher_user, riding_rudo, rudo, rudo_enrolment, tapiwa,
    grade4, majuru, year,
):
    """
    ★ **Deprecate** MKS.

    Both report methods carry the narrowing commented out — verbatim, down to
    the stray spacing on the closing brace:

        //    if(($userdata["role_id"] == 2) && ($userdata["class_teacher"] == "yes")){
        // $data["classlist"] =   $this->customlib->getClassbyteacher($userdata["id"]);
            if (!empty($data["classlist"])) { ... }
        //   }

    …while `$carray` is still built from `$this->class_model->get()`. The guard
    is disabled and the data is not narrowed.

    Here `?mine=true` narrows to the caller's actual class-sections, from the
    allocation data rather than a hardcoded `role_id == 2` (BR-ACAD-009).
    """
    from apps.academics.models import ClassLevel, ClassSection, ClassTeacher, Section
    from apps.learners.models import Enrolment

    other = ClassSection.objects.create(
        class_level=ClassLevel.objects.create(name="Grade 5", sequence=5),
        section=Section.objects.create(name="B"),
    )
    Enrolment.objects.create(
        learner=tapiwa, academic_year=year, class_section=other, roll_no="02"
    )
    transport_service.allocate(learner=tapiwa, route=majuru, academic_year=year)
    ClassTeacher.objects.create(
        teacher=teacher_user, class_section=grade4, academic_year=year
    )

    narrowed = teacher_client.get(reverse("v1:transport:roll"), {"mine": "true"})
    assert narrowed.data["total_riders"] == 1
    assert narrowed.data["rows"][0]["admission_no"] == rudo.admission_no

    # Both riders exist; the teacher's view is narrowed, not the data.
    assert transport_service.transport_roll()["total_riders"] == 2


def test_parity_a_learner_cannot_manage_routes(teacher_client):
    """
    ★ **Deprecate** MKS. `user/Route.php` (a logged-in learner) and
    `parent/Route.php` (a guardian) have **zero permission checks across three
    methods each**, including `delete($id)`.
    """
    assert teacher_client.post(
        reverse("v1:transport:route-list"), {}, format="json"
    ).status_code == 403
    assert teacher_client.delete(
        reverse("v1:transport:route-detail", args=[1])
    ).status_code == 403


def test_parity_vehicle_assignment_is_gated(teacher_client, admin_client, majuru, bus):
    """
    ★ **Deprecate** MKS. `admin/Vehroute.php` has **one permission check across
    four methods**: `edit($id)` and `delete($id)` have none, so any authenticated
    admin-area user could reassign or delete a bus's route.
    """
    assert (
        teacher_client.get(reverse("v1:transport:assignment-list")).status_code == 403
    )

    assignment = transport_service.assign_vehicle(
        route=majuru, vehicle=bus, effective_from=date(2026, 1, 5)
    )
    assert teacher_client.post(
        reverse("v1:transport:assignment-release", args=[assignment.pk]),
        {},
        format="json",
    ).status_code == 403


# ------------------------------------------------------------------- money


def test_parity_the_fare_is_not_a_float():
    """
    ★ **Deprecate** MKS. `transport_route.fare float(10,2)`, and
    `student_transport_fees.amount`, `.amount_discount` and `.amount_fine` —
    **four money columns as floats**, in tables whose purpose is money.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, column_name, data_type, numeric_scale
            FROM information_schema.columns
            WHERE table_name LIKE 'transport_%'
            AND column_name IN ('fare', 'amount')
            """
        )
        rows = cursor.fetchall()

    assert rows
    for table, column, data_type, scale in rows:
        assert data_type == "numeric", f"{table}.{column} is {data_type}"
        assert scale == 4, f"{table}.{column} has scale {scale}"


def test_parity_the_fare_survives_a_repricing(riding_rudo, majuru):
    """
    ★ **Improve** MKS. Legacy read `transport_route.fare` whenever it rendered
    the roll, so raising a fare silently restated what every existing rider was
    shown as owing.
    """
    majuru.fare = Decimal("99.99")
    majuru.save(update_fields=["fare"])
    riding_rudo.refresh_from_db()

    assert riding_rudo.fare == Decimal("34.0000")


def test_parity_there_is_one_fee_ledger(
    riding_rudo, rudo_invoice, term1, chart, period
):
    """
    ★ **Deprecate** MKS. Transport was billed through `student_transport_fees` —
    a **parallel fee table** the fee ledger knew nothing about — so a learner had
    two balances and neither was complete.

    A fare is now a line on the invoice the learner already has.
    """
    before = rudo_invoice.total
    charge = transport_service.charge_term(allocation=riding_rudo, term=term1)
    rudo_invoice.refresh_from_db()

    assert charge.invoice_line.invoice_id == rudo_invoice.pk
    assert rudo_invoice.total == before + Decimal("34.0000")

    # And there is no second fee table to disagree with it.
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT COUNT(*) FROM information_schema.tables
            WHERE table_name = 'transport_studenttransportfee'
            """
        )
        assert cursor.fetchone()[0] == 0


def test_parity_the_fare_reaches_the_ledger(
    riding_rudo, rudo_invoice, term1, chart, period, posting_on
):
    """
    **Improve** MKS. Legacy posted nothing anywhere; the fare now credits its own
    income account rather than being buried in tuition.
    """
    from apps.finance.services import ledger_service

    tuition_before = ledger_service.account_balance(chart["4000"])["balance"]
    transport_service.charge_term(allocation=riding_rudo, term=term1)

    assert ledger_service.account_balance(chart["4400"])["balance"] == Decimal(
        "34.0000"
    )
    assert (
        ledger_service.account_balance(chart["4000"])["balance"] == tuition_before
    ), "the fare did not land in tuition income"


# -------------------------------------------------------------- allocation


def test_parity_allocation_is_a_record_not_a_column(riding_rudo, rudo, chitungwiza):
    """
    ★ **Deprecate** MKS. `students.vehroute_id int(11)`, set to `0` when the form
    was blank: one integer on the learner, no dates, no history, and a dangling
    `0` for every learner who does not ride.
    """
    from apps.learners.models import Learner

    learner_fields = {f.name for f in Learner._meta.get_fields()}
    assert "vehroute_id" not in learner_fields
    assert "vehroute" not in learner_fields

    transport_service.change_route(
        learner=rudo, to_route=chitungwiza, moved_on=date(2026, 5, 1)
    )
    assert TransportAllocation.objects.filter(learner=rudo).count() == 2


def test_parity_a_walker_has_no_dangling_route(tapiwa):
    """A learner who does not ride simply has no allocation."""
    assert not tapiwa.transport_allocations.exists()
    assert transport_service.learner_history(learner=tapiwa)["rows"] == []


def test_parity_a_learner_rides_a_route_not_a_bus(
    riding_rudo, majuru, chitungwiza, bus
):
    """
    ★ **Deprecate** MKS. `vehroute_id` pointed at `vehicle_routes`, so moving a
    vehicle onto another route silently moved every learner assigned to it.
    """
    allocation_fields = {f.name for f in TransportAllocation._meta.get_fields()}
    assert "route" in allocation_fields
    assert "vehicle" not in allocation_fields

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
    assert riding_rudo.route_id == majuru.pk


def test_parity_ending_does_not_overwrite_the_start(riding_rudo):
    """
    **Improve** MKS — the same defect shape as the library, inventory and
    dormitory: one column holding two meanings.
    """
    transport_service.end_ride(allocation=riding_rudo, ended_on=date(2026, 6, 30))
    riding_rudo.refresh_from_db()

    assert riding_rudo.started_on == date(2026, 1, 12)
    assert riding_rudo.ended_on == date(2026, 6, 30)

    field_names = {f.name for f in TransportAllocation._meta.get_fields()}
    assert "is_active" not in field_names
    assert "is_ended" not in field_names


# ------------------------------------------------------------------ schema


def test_parity_the_bus_count_is_not_stored(majuru, bus, second_bus):
    """
    ★ **Deprecate** MKS. `transport_route.no_of_vehicle int` was written on
    create and edit, never reconciled against `vehicle_routes`, and read only in
    the `user/` and `parent/` views — the controllers with no permission checks.
    """
    route_fields = {f.name for f in Route._meta.get_fields()}
    assert "no_of_vehicle" not in route_fields

    transport_service.assign_vehicle(route=majuru, vehicle=bus)
    transport_service.assign_vehicle(route=majuru, vehicle=second_bus)
    assert transport_service.current_vehicles(route=majuru).count() == 2


def test_parity_a_vehicle_assignment_has_an_end_date():
    """
    **Deprecate** MKS. `vehicle_routes` had `route_id`, `vehicle_id` and a
    `created_at` and nothing else, so taking a bus off a route meant deleting the
    row — which erased that it had ever served it.
    """
    field_names = {f.name for f in VehicleAssignment._meta.get_fields()}
    assert "effective_from" in field_names
    assert "effective_to" in field_names


def test_parity_there_is_one_vehicle_register(bus, majuru):
    """
    ★ **Improve** MKS. `vehicles` was a second register beside the fleet: the
    driver as `varchar(50)`, the year as `varchar(4)`, **no `is_active` column at
    all**, and defaults of the literal string `'None'`.

    A bus on a route is the same `fleet.Vehicle` whose fuel and repairs are
    booked to its own cost centre.
    """
    from apps.fleet.models import Vehicle

    assignment = transport_service.assign_vehicle(route=majuru, vehicle=bus)
    assert isinstance(assignment.vehicle, Vehicle)
    assert assignment.vehicle.cost_centre_id is not None


def test_parity_booleans_and_timestamps_have_real_types():
    """
    **Deprecate** MKS. `transport_route.is_active varchar(255) DEFAULT 'no'` —
    and **every route in the production data is `'no'`** — beside
    `updated_at varchar(50)` and a real `created_at timestamp`.
    `student_transport_fees.date` was a `varchar(50)`.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_name LIKE 'transport_%'
            AND column_name IN ('is_active', 'created_at', 'updated_at',
                                'started_on', 'effective_from')
            """
        )
        rows = cursor.fetchall()

    assert rows
    for table, column, data_type in rows:
        if column == "is_active":
            expected = "boolean"
        elif column in ("started_on", "effective_from"):
            expected = "date"
        else:
            expected = "timestamp with time zone"
        assert data_type == expected, f"{table}.{column} is {data_type}"


def test_parity_a_route_is_born_active(admin_client):
    r = admin_client.post(
        reverse("v1:transport:route-list"),
        {"code": "ZZ1", "title": "Test Route", "fare": "10.00"},
        format="json",
    )
    assert r.status_code == 201
    assert r.data["is_active"] is True


def test_parity_the_route_is_a_foreign_key_not_a_title(majuru, riding_rudo):
    """
    **Deprecate** MKS. `searchTransportDetails()` matched on
    `transport_route.route_title` and `vehicles.vehicle_no` — **name strings** —
    so renaming a route or renumbering a bus broke the search.
    """
    assert riding_rudo.route_id == majuru.pk

    majuru.title = "Majuru 1 (revised)"
    majuru.save(update_fields=["title"])
    riding_rudo.refresh_from_db()
    assert riding_rudo.route.title == "Majuru 1 (revised)"


def test_parity_no_raw_sql_interpolation():
    """
    **Deprecate** MKS. `Route_model::getClass()` and `::getSection()` interpolate
    `$student_id` and `$class_id` straight into `$this->db->query()`:

        "... WHERE student_id = $student_id"
        "... where student_session.class_id = ".$class_id." and ..."

    Neither has a caller anywhere in the application, so it was a **latent**
    injection sink rather than a reachable one — but it was one caller away.
    Every query here goes through the ORM.
    """
    import inspect

    source = inspect.getsource(transport_service)
    assert ".raw(" not in source
    assert "cursor.execute" not in source
