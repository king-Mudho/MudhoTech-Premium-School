"""
Functional parity — Dormitory.

Two defining defects: a boarder roll behind no permission with its scoping
commented out, and a module duplicated four ways with the authorisation removed
from three of the copies.
"""

from datetime import date
from decimal import Decimal

import pytest
from django.db import connection
from django.urls import reverse

from apps.dormitory.models import Hostel, Room, RoomAllocation
from apps.dormitory.services import allocation_service
from apps.dormitory.services.allocation_service import DormitoryError

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------ ★ the roll


def test_parity_the_boarder_roll_needs_a_permission(cashier_client, admin_client):
    """
    ★ **Deprecate** MKS.

    `admin/Hostelroom.php` has four `hasPrivilege` calls across eight methods.
    The two without one are `studenthosteldetails()` and `printHostelReport()` —
    the screens listing every boarder's name, admission number, mobile number
    and **guardian's phone number**.

    The roll now has its own permission code, `dormitory.report`.
    """
    assert cashier_client.get(reverse("v1:dormitory:roll")).status_code == 403
    assert admin_client.get(reverse("v1:dormitory:roll")).status_code == 200


def test_parity_the_class_teacher_narrowing_is_applied(
    teacher_client, teacher_user, boarded_rudo, rudo, anesu, girls_room_2, year
):
    """
    ★ **Deprecate** MKS.

    In both report methods the narrowing is commented out:

        // if(($userdata["role_id"] == 2) && ($userdata["class_teacher"] == "yes")){
        // $data["classlist"] = $this->customlib->getClassbyteacher($userdata["id"]);
        ...
        // }

    …while `$carray` is still built from `$this->class_model->get()` — *every*
    class — and passed to `studentHostelDetails($carray)`. The guard is disabled
    and the data is not narrowed.

    Here `?mine=true` narrows to the caller's actual class-sections, from the
    allocation data rather than a hardcoded `role_id == 2` (BR-ACAD-009).
    """
    from apps.academics.models import (
        ClassLevel,
        ClassSection,
        ClassTeacher,
        Section,
    )
    from apps.learners.models import Enrolment

    level = ClassLevel.objects.create(name="Form 2", sequence=2)
    mine = ClassSection.objects.create(
        class_level=level, section=Section.objects.create(name="A")
    )
    theirs = ClassSection.objects.create(
        class_level=level, section=Section.objects.create(name="B")
    )
    Enrolment.objects.create(
        learner=rudo, academic_year=year, class_section=mine, roll_no="01"
    )
    Enrolment.objects.create(
        learner=anesu, academic_year=year, class_section=theirs, roll_no="02"
    )
    allocation_service.allocate(
        learner=anesu, room=girls_room_2, academic_year=year
    )
    ClassTeacher.objects.create(
        teacher=teacher_user, class_section=mine, academic_year=year
    )

    narrowed = teacher_client.get(reverse("v1:dormitory:roll"), {"mine": "true"})
    assert narrowed.data["total_boarders"] == 1
    assert narrowed.data["rows"][0]["admission_no"] == rudo.admission_no

    # Both boarders exist; the teacher's view is narrowed, not the data.
    assert allocation_service.boarder_roll()["total_boarders"] == 2


# --------------------------------------------------- ★ the stripped copies


def test_parity_there_is_one_hostel_endpoint_and_it_needs_a_login():
    """
    ★ **Deprecate** MKS.

    The module is duplicated four ways — `admin/`, `user/`, `parent/` — and
    three copies have the `hasPrivilege` calls deleted. **17 of 35 methods have
    no permission check.** `user/Hostel.php` extends bare `CI_Controller` rather
    than a session-checked base, so it requires no login at all, and it still
    exposes `create()`, `edit()` and `delete()` — while redirecting to
    `admin/hostel/index` and loading `admin/hostel/createhostel`.
    """
    from rest_framework.test import APIClient

    client = APIClient()
    for response in (
        client.get(reverse("v1:dormitory:hostel-list")),
        client.post(
            reverse("v1:dormitory:hostel-list"),
            {"code": "X", "name": "X"},
            format="json",
        ),
        client.delete(reverse("v1:dormitory:hostel-detail", args=[1])),
    ):
        assert response.status_code in (401, 403)


def test_parity_a_learner_cannot_manage_rooms(teacher_client):
    """
    ★ **Deprecate** MKS. `user/Hostelroom.php` extends `Student_Controller` — so
    a logged-in *learner* — and has zero permission checks across `create()`,
    `edit()` and `delete()`.
    """
    assert teacher_client.post(
        reverse("v1:dormitory:room-list"), {}, format="json"
    ).status_code == 403
    assert teacher_client.delete(
        reverse("v1:dormitory:room-detail", args=[1])
    ).status_code == 403


# ------------------------------------------------------------- allocation


def test_parity_allocation_is_a_record_not_a_column(boarded_rudo, rudo, girls_room_2):
    """
    ★ **Deprecate** MKS. `students.hostel_room_id int(11) NOT NULL` — one integer
    on the learner, overwritten on every move. Nothing could say who was in a
    room last term, and `NOT NULL` with no default meant a day scholar carried
    `0`: a reference to a room that does not exist.
    """
    from apps.learners.models import Learner

    learner_fields = {f.name for f in Learner._meta.get_fields()}
    assert "hostel_room_id" not in learner_fields
    assert "hostel_room" not in learner_fields

    allocation_service.transfer(
        learner=rudo, to_room=girls_room_2, moved_on=date(2026, 5, 1)
    )
    assert RoomAllocation.objects.filter(learner=rudo).count() == 2


def test_parity_a_day_scholar_has_no_dangling_room(rudo):
    """A learner who does not board simply has no allocation."""
    assert not rudo.room_allocations.exists()
    assert allocation_service.learner_history(learner=rudo)["rows"] == []


def test_parity_capacity_is_enforced_not_merely_captured(
    rudo, anesu, girls_room, year, db, seeded
):
    """
    ★ **Deprecate** MKS. `hostel.intake` and `hostel_rooms.no_of_bed` were
    validated as required on four controllers and read by **none**.
    """
    from apps.learners.models import Learner

    for learner in (rudo, anesu):
        allocation_service.allocate(
            learner=learner, room=girls_room, academic_year=year
        )

    third = Learner.objects.create(
        admission_no="ADM00601", first_name="Third", last_name="Test", gender="female"
    )
    with pytest.raises(DormitoryError) as exc:
        allocation_service.allocate(learner=third, room=girls_room, academic_year=year)
    assert exc.value.code == "room_full"


def test_parity_the_hostel_type_is_checked(tapiwa, girls_room, year):
    """
    ★ **Improve** MKS. `Customlib::getHostaltype()` returned a hardcoded
    `Girls`/`Boys`/`Combine` array stored into a `varchar(50)`, and **nothing
    ever compared an allocation against it**.
    """
    with pytest.raises(DormitoryError) as exc:
        allocation_service.allocate(learner=tapiwa, room=girls_room, academic_year=year)
    assert exc.value.code == "hostel_type_mismatch"


def test_parity_vacating_does_not_overwrite_the_start_date(boarded_rudo):
    """
    **Improve** MKS — the same defect shape as the library and inventory: one
    column holding two meanings, the first destroyed by the second.
    """
    allocation_service.vacate(allocation=boarded_rudo, vacated_on=date(2026, 6, 30))
    boarded_rudo.refresh_from_db()

    assert boarded_rudo.allocated_on == date(2026, 1, 12)
    assert boarded_rudo.vacated_on == date(2026, 6, 30)
    # No flag: whether the bed is still held is derived from the dates.
    field_names = {f.name for f in RoomAllocation._meta.get_fields()}
    assert "is_vacated" not in field_names
    assert "is_active" not in field_names


# ------------------------------------------------------------------ schema


def test_parity_the_boarding_fee_is_not_a_float():
    """
    ★ **Deprecate** MKS. `hostel_rooms.cost_per_bed float(10,2)` — money as a
    single-precision float, written by four controllers and **read by none**.
    Boarding was never billed from it.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT data_type, numeric_scale
            FROM information_schema.columns
            WHERE table_name = 'dormitory_room' AND column_name = 'boarding_fee'
            """
        )
        data_type, scale = cursor.fetchone()

    assert data_type == "numeric"
    assert scale == 4


def test_parity_the_boarding_fee_is_read(boarded_rudo):
    """It reaches the occupancy report as expected boarding revenue."""
    result = allocation_service.occupancy()
    row = next(r for r in result["rows"] if r["room_no"] == "G1")
    assert row["expected_fees"] == Decimal("250.0000")
    assert result["expected_fees"] == Decimal("250.0000")


def test_parity_booleans_are_booleans_and_timestamps_are_timestamps():
    """
    **Deprecate** MKS. `hostel.is_active varchar(255) DEFAULT 'no'` — never set
    by `create()` and never read by anything, so every hostel was born inactive
    and it made no difference. `updated_at varchar(50)` sat beside a real
    `created_at timestamp`.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_name LIKE 'dormitory_%'
            AND column_name IN ('is_active', 'created_at', 'updated_at')
            """
        )
        rows = cursor.fetchall()

    assert rows
    for table, column, data_type in rows:
        expected = "boolean" if column == "is_active" else "timestamp with time zone"
        assert data_type == expected, f"{table}.{column} is {data_type}"


def test_parity_a_hostel_is_born_active(admin_client):
    r = admin_client.post(
        reverse("v1:dormitory:hostel-list"),
        {"code": "ZZ", "name": "Test House"},
        format="json",
    )
    assert r.status_code == 201
    assert r.data["is_active"] is True


def test_parity_creating_cannot_overwrite_another_hostel(admin_client, girls_house):
    """
    **Deprecate** MKS. `Hostel_model::addhostel()` was one function doing
    insert-or-update on the presence of `id`, so a forged `id` in a create post
    silently overwrote another hostel.
    """
    r = admin_client.post(
        reverse("v1:dormitory:hostel-list"),
        {"id": girls_house.pk, "code": "FORGED", "name": "Forged"},
        format="json",
    )
    assert r.status_code == 201
    assert r.data["id"] != girls_house.pk

    girls_house.refresh_from_db()
    assert girls_house.name == "Nyasha House", "the original is untouched"


def test_parity_the_hostel_is_a_foreign_key_not_a_name(girls_house, girls_room):
    """
    **Deprecate** MKS. `Hostelroom_model::searchHostelDetails()` matched on
    `hostel.hostel_name` — a name string — so renaming a house broke the search.
    """
    assert girls_room.hostel_id == girls_house.pk

    girls_house.name = "Renamed House"
    girls_house.save(update_fields=["name"])
    girls_room.refresh_from_db()
    assert girls_room.hostel.name == "Renamed House"
