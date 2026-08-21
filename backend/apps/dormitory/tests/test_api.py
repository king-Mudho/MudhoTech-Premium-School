"""API tests — routes, permissions, money-as-string, exports."""

from datetime import date

import pytest
from django.urls import reverse

from apps.dormitory.services import allocation_service

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------- hostels


def test_list_hostels(admin_client, girls_house, girls_room):
    r = admin_client.get(reverse("v1:dormitory:hostel-list"))
    assert r.status_code == 200
    row = next(x for x in r.data["results"] if x["code"] == "GH")
    assert row["hostel_type_display"] == "Girls"
    assert row["room_count"] == 1


def test_create_a_hostel(admin_client):
    r = admin_client.post(
        reverse("v1:dormitory:hostel-list"),
        {"code": "NH", "name": "New House", "hostel_type": "boys", "intake": 40},
        format="json",
    )
    assert r.status_code == 201
    assert r.data["is_active"] is True, "a hostel is born active, not 'no'"


def test_a_hostel_with_rooms_cannot_be_deleted(admin_client, girls_house, girls_room):
    r = admin_client.delete(
        reverse("v1:dormitory:hostel-detail", args=[girls_house.pk])
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "hostel_has_rooms"


def test_hostels_can_be_filtered_and_searched(admin_client, girls_house, boys_house):
    r = admin_client.get(
        reverse("v1:dormitory:hostel-list"), {"hostel_type": "girls"}
    )
    assert r.data["count"] == 1

    r = admin_client.get(reverse("v1:dormitory:hostel-list"), {"search": "Tafara"})
    assert r.data["count"] == 1


# ------------------------------------------------------------------ rooms


def test_a_room_reports_its_free_beds(admin_client, girls_room, boarded_rudo):
    r = admin_client.get(reverse("v1:dormitory:room-detail", args=[girls_room.pk]))
    assert r.status_code == 200
    assert r.data["beds_taken"] == 1
    assert r.data["beds_free"] == 1
    assert isinstance(r.data["boarding_fee"], str), "API_CONVENTIONS §8"


def test_a_room_with_history_cannot_be_deleted(admin_client, girls_room, boarded_rudo):
    r = admin_client.delete(reverse("v1:dormitory:room-detail", args=[girls_room.pk]))
    assert r.status_code == 409
    assert r.data["error"]["code"] == "room_has_allocations"


# ------------------------------------------------------------ allocations


def test_allocate_a_bed(admin_client, rudo, girls_room, year):
    r = admin_client.post(
        reverse("v1:dormitory:allocation-list"),
        {
            "learner": rudo.pk,
            "room": girls_room.pk,
            "academic_year": year.pk,
            "allocated_on": "2026-01-12",
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["is_current"] is True
    assert r.data["vacated_on"] is None


def test_allocating_a_boy_to_a_girls_hostel_is_a_conflict(
    admin_client, tapiwa, girls_room, year
):
    r = admin_client.post(
        reverse("v1:dormitory:allocation-list"),
        {"learner": tapiwa.pk, "room": girls_room.pk, "academic_year": year.pk},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "hostel_type_mismatch"


def test_filling_a_room_is_a_conflict(admin_client, rudo, anesu, girls_room, year, db, seeded):
    from apps.learners.models import Learner

    third = Learner.objects.create(
        admission_no="ADM00501", first_name="Third", last_name="Test", gender="female"
    )
    for learner in (rudo, anesu):
        allocation_service.allocate(
            learner=learner, room=girls_room, academic_year=year
        )

    r = admin_client.post(
        reverse("v1:dormitory:allocation-list"),
        {"learner": third.pk, "room": girls_room.pk, "academic_year": year.pk},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "room_full"


def test_vacate_a_bed(admin_client, boarded_rudo):
    r = admin_client.post(
        reverse("v1:dormitory:allocation-vacate", args=[boarded_rudo.pk]),
        {"vacated_on": "2026-06-30", "reason": "Term ended"},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["vacated_on"] == "2026-06-30"
    assert r.data["is_current"] is False
    assert r.data["allocated_on"] == "2026-01-12", "the start date is untouched"


def test_transfer_between_rooms(admin_client, boarded_rudo, rudo, girls_room_2):
    r = admin_client.post(
        reverse("v1:dormitory:allocation-transfer"),
        {"learner": rudo.pk, "to_room": girls_room_2.pk, "moved_on": "2026-05-01"},
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["room_no"] == "G2"

    boarded_rudo.refresh_from_db()
    assert boarded_rudo.vacated_on == date(2026, 5, 1)


def test_allocations_can_be_filtered_to_current(admin_client, boarded_rudo):
    r = admin_client.get(
        reverse("v1:dormitory:allocation-list"), {"current": "true"}
    )
    assert r.data["count"] == 1

    allocation_service.vacate(allocation=boarded_rudo, vacated_on=date(2026, 6, 30))
    r = admin_client.get(
        reverse("v1:dormitory:allocation-list"), {"current": "true"}
    )
    assert r.data["count"] == 0
    r = admin_client.get(
        reverse("v1:dormitory:allocation-list"), {"current": "false"}
    )
    assert r.data["count"] == 1


def test_an_allocation_cannot_be_edited(admin_client, boarded_rudo):
    """Vacating and transferring are the only ways it changes."""
    r = admin_client.put(
        reverse("v1:dormitory:allocation-detail", args=[boarded_rudo.pk]),
        {"vacated_on": "2020-01-01"},
        format="json",
    )
    assert r.status_code == 405


# ------------------------------------------------------------------ reports


def test_the_boarder_roll(admin_client, boarded_rudo):
    r = admin_client.get(reverse("v1:dormitory:roll"))
    assert r.status_code == 200
    assert r.data["total_boarders"] == 1
    assert r.data["rows"][0]["name"] == "Rudo Chikafu"
    assert isinstance(r.data["rows"][0]["boarding_fee"], str), "API_CONVENTIONS §8"


def test_the_boarder_roll_exports(admin_client, boarded_rudo):
    r = admin_client.get(reverse("v1:dormitory:roll"), {"export": "csv"})
    assert r.status_code == 200
    assert r["Content-Type"] == "text/csv"
    assert "ADM00201" in r.content.decode()


def test_occupancy(admin_client, boarded_rudo, girls_room_2):
    r = admin_client.get(reverse("v1:dormitory:occupancy"))
    assert r.status_code == 200
    assert r.data["total_beds"] == 5
    assert r.data["total_taken"] == 1
    assert r.data["total_free"] == 4
    assert r.data["expected_fees"] == "250.0000"


def test_occupancy_exports(admin_client, boarded_rudo):
    r = admin_client.get(reverse("v1:dormitory:occupancy"), {"export": "csv"})
    assert r.status_code == 200
    assert "TOTAL" in r.content.decode()


def test_the_hostel_summary(admin_client, boarded_rudo, girls_house):
    r = admin_client.get(reverse("v1:dormitory:summary"))
    assert r.status_code == 200
    row = next(x for x in r.data["rows"] if x["code"] == "GH")
    assert row["taken"] == 1
    assert row["intake"] == 100
    assert row["over_intake"] is False


def test_learner_history_needs_a_learner(admin_client):
    r = admin_client.get(reverse("v1:dormitory:history"))
    assert r.status_code == 400
    assert r.data["error"]["code"] == "learner_required"


def test_learner_history(admin_client, boarded_rudo, rudo, girls_room_2):
    allocation_service.transfer(
        learner=rudo, to_room=girls_room_2, moved_on=date(2026, 5, 1)
    )
    r = admin_client.get(reverse("v1:dormitory:history"), {"learner": rudo.pk})
    assert r.status_code == 200
    assert len(r.data["rows"]) == 2


def test_a_bad_date_is_a_400(admin_client):
    r = admin_client.get(reverse("v1:dormitory:roll"), {"as_of": "not-a-date"})
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_date"


# -------------------------------------------------------------- permissions


def test_a_teacher_cannot_touch_hostels_or_allocations(teacher_client, girls_house):
    """
    ★ In MKS, `user/Hostelroom.php` gave a logged-in student `create`, `edit` and
    `delete` on rooms with no permission check at all.
    """
    assert (
        teacher_client.get(reverse("v1:dormitory:hostel-list")).status_code == 403
    )
    assert (
        teacher_client.get(reverse("v1:dormitory:allocation-list")).status_code == 403
    )
    assert teacher_client.get(reverse("v1:dormitory:room-list")).status_code == 403


def test_a_teacher_sees_the_roll_only_for_their_own_classes(
    teacher_client, teacher_user, boarded_rudo, rudo, year, db, seeded
):
    """
    ★ **The defect this module exists to fix.**

    `studenthosteldetails()` and `printHostelReport()` have no permission check,
    and the class-teacher narrowing beside them is commented out while `$carray`
    is still built from every class — so any authenticated admin-area user saw
    every boarder, with guardian phone numbers.

    Here the roll needs `dormitory.report`, and `?mine=true` narrows it to the
    classes the caller actually teaches.
    """
    from apps.academics.models import (
        ClassLevel,
        ClassSection,
        ClassTeacher,
        Section,
    )
    from apps.learners.models import Enrolment

    level = ClassLevel.objects.create(name="Form 1", sequence=1)
    section = Section.objects.create(name="A")
    class_section = ClassSection.objects.create(class_level=level, section=section)
    Enrolment.objects.create(
        learner=rudo, academic_year=year, class_section=class_section, roll_no="01"
    )

    # Not their class yet: the narrowed roll is empty.
    r = teacher_client.get(reverse("v1:dormitory:roll"), {"mine": "true"})
    assert r.status_code == 200, "the grant works"
    assert r.data["total_boarders"] == 0

    ClassTeacher.objects.create(
        teacher=teacher_user, class_section=class_section, academic_year=year
    )
    r = teacher_client.get(reverse("v1:dormitory:roll"), {"mine": "true"})
    assert r.data["total_boarders"] == 1


def test_a_cashier_is_locked_out_of_the_roll(cashier_client):
    """`HasModulePermission` fails closed — no dormitory grant, no roll."""
    assert cashier_client.get(reverse("v1:dormitory:roll")).status_code == 403
    assert cashier_client.get(reverse("v1:dormitory:occupancy")).status_code == 403


def test_anonymous_is_rejected():
    """
    ★ `user/Hostel.php` extends bare `CI_Controller` — no login required at all —
    and exposes `create`, `edit` and `delete`.
    """
    from rest_framework.test import APIClient

    client = APIClient()
    assert client.get(reverse("v1:dormitory:hostel-list")).status_code in (401, 403)
    assert client.post(
        reverse("v1:dormitory:hostel-list"), {"code": "X", "name": "X"}, format="json"
    ).status_code in (401, 403)
    assert client.delete(
        reverse("v1:dormitory:hostel-detail", args=[1])
    ).status_code in (401, 403)
