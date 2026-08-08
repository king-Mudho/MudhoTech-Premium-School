"""Attendance API: register, marking, reports, permissions."""

from datetime import timedelta

import pytest
from django.urls import reverse

from apps.attendance.models import LearnerAttendance


@pytest.mark.django_db
def test_register_returns_every_enrolled_learner(
    admin_client, year, grade4, enrolments, today
):
    response = admin_client.get(
        reverse("v1:attendance:register"),
        {"academic_year": year.id, "class_section": grade4.id, "date": str(today)},
    )
    assert response.status_code == 200
    assert len(response.data) == 3
    assert response.data[0]["marked"] is False
    assert response.data[0]["attendance_type"] is None


@pytest.mark.django_db
def test_register_requires_parameters(admin_client):
    response = admin_client.get(reverse("v1:attendance:register"))
    assert response.status_code == 400
    assert response.data["error"]["code"] == "missing_parameter"


@pytest.mark.django_db
def test_register_unknown_class_returns_404(admin_client, year, today):
    response = admin_client.get(
        reverse("v1:attendance:register"),
        {"academic_year": year.id, "class_section": 99999, "date": str(today)},
    )
    assert response.status_code == 404


@pytest.mark.django_db
def test_mark_register(admin_client, year, grade4, enrolments, types, today):
    response = admin_client.post(
        reverse("v1:attendance:mark-register"),
        {
            "academic_year": year.id,
            "class_section": grade4.id,
            "date": str(today),
            "entries": [
                {"enrolment": enrolments[0].id, "attendance_type": types["absent"].id},
                {"enrolment": enrolments[1].id, "attendance_type": types["present"].id},
                {"enrolment": enrolments[2].id, "attendance_type": types["present"].id},
            ],
        },
        format="json",
    )
    assert response.status_code == 200
    assert response.data["created"] == 3
    assert response.data["newly_absent"] == [enrolments[0].id]


@pytest.mark.django_db
def test_marking_twice_updates_not_duplicates(
    admin_client, year, grade4, enrolments, types, today
):
    payload = {
        "academic_year": year.id,
        "class_section": grade4.id,
        "date": str(today),
        "entries": [
            {"enrolment": enrolments[0].id, "attendance_type": types["present"].id}
        ],
    }
    admin_client.post(reverse("v1:attendance:mark-register"), payload, format="json")
    again = admin_client.post(
        reverse("v1:attendance:mark-register"), payload, format="json"
    )
    assert again.data["created"] == 0
    assert again.data["updated"] == 1
    assert LearnerAttendance.objects.count() == 1


@pytest.mark.django_db
def test_duplicate_learner_in_one_payload_is_rejected(
    admin_client, year, grade4, enrolments, types, today
):
    response = admin_client.post(
        reverse("v1:attendance:mark-register"),
        {
            "academic_year": year.id,
            "class_section": grade4.id,
            "date": str(today),
            "entries": [
                {"enrolment": enrolments[0].id, "attendance_type": types["present"].id},
                {"enrolment": enrolments[0].id, "attendance_type": types["absent"].id},
            ],
        },
        format="json",
    )
    assert response.status_code == 400
    assert "entries" in response.data["error"]["details"]


@pytest.mark.django_db
def test_future_register_is_rejected(
    admin_client, year, grade4, enrolments, types, today
):
    response = admin_client.post(
        reverse("v1:attendance:mark-register"),
        {
            "academic_year": year.id,
            "class_section": grade4.id,
            "date": str(today + timedelta(days=1)),
            "entries": [
                {"enrolment": enrolments[0].id, "attendance_type": types["present"].id}
            ],
        },
        format="json",
    )
    assert response.status_code == 400
    assert response.data["error"]["code"] == "future_date"


@pytest.mark.django_db
def test_mark_holiday_endpoint(admin_client, year, grade4, enrolments, types, today):
    response = admin_client.post(
        reverse("v1:attendance:mark-holiday"),
        {
            "academic_year": year.id,
            "class_section": grade4.id,
            "date": str(today),
            "remark": "Independence Day",
        },
        format="json",
    )
    assert response.status_code == 200
    assert response.data["created"] == 3
    assert (
        LearnerAttendance.objects.filter(attendance_type=types["holiday"]).count() == 3
    )


@pytest.mark.django_db
def test_staff_register_endpoint(admin_client, staff_member, types, today):
    response = admin_client.post(
        reverse("v1:attendance:mark-staff-register"),
        {
            "date": str(today),
            "entries": [
                {"staff": staff_member.id, "attendance_type": types["present"].id}
            ],
        },
        format="json",
    )
    assert response.status_code == 200
    assert response.data["created"] == 1


@pytest.mark.django_db
def test_summary_endpoint(admin_client, enrolments, types, today):
    LearnerAttendance.objects.create(
        enrolment=enrolments[0], date=today, attendance_type=types["present"]
    )
    response = admin_client.get(
        reverse("v1:attendance:summary"), {"enrolment": enrolments[0].id}
    )
    assert response.status_code == 200
    assert response.data["days_present"] == 1
    assert response.data["attendance_rate"] == 100.0


@pytest.mark.django_db
def test_summary_requires_enrolment(admin_client):
    response = admin_client.get(reverse("v1:attendance:summary"))
    assert response.status_code == 400
    assert response.data["error"]["code"] == "missing_parameter"


@pytest.mark.django_db
def test_report_endpoint_and_csv(
    admin_client, year, grade4, enrolments, types, today
):
    LearnerAttendance.objects.create(
        enrolment=enrolments[0], date=today, attendance_type=types["absent"]
    )
    params = {
        "academic_year": year.id,
        "class_section": grade4.id,
        "date_from": str(today - timedelta(days=1)),
        "date_to": str(today),
    }

    json_response = admin_client.get(reverse("v1:attendance:report"), params)
    assert json_response.status_code == 200
    assert json_response.data[0]["absent"] == 1

    csv_response = admin_client.get(
        reverse("v1:attendance:report"), {**params, "export": "csv"}
    )
    assert csv_response.status_code == 200
    assert csv_response["Content-Type"] == "text/csv"
    assert "Date,Present,Absent,Total" in csv_response.content.decode()


@pytest.mark.django_db
def test_marks_list_is_paginated_and_filterable(
    admin_client, enrolments, types, today
):
    LearnerAttendance.objects.create(
        enrolment=enrolments[0], date=today, attendance_type=types["present"]
    )
    response = admin_client.get(reverse("v1:attendance:learner-mark-list"))
    assert response.status_code == 200
    for key in ("count", "page", "page_size", "total_pages", "results"):
        assert key in response.data

    filtered = admin_client.get(
        reverse("v1:attendance:learner-mark-list"),
        {"attendance_type": types["absent"].id},
    )
    assert filtered.data["count"] == 0


@pytest.mark.django_db
def test_attendance_type_rejects_html_short_code(admin_client, types):
    """BR-ATT-001 enforced at the API boundary."""
    response = admin_client.patch(
        reverse("v1:attendance:type-detail", args=[types["present"].id]),
        {"short_code": '<b class="text text-success">P</b>'},
        format="json",
    )
    assert response.status_code == 400
    assert "short_code" in response.data["error"]["details"]


# ---------------------------------------------------------------- permissions


@pytest.mark.django_db
def test_teacher_can_take_a_register(
    teacher_client, year, grade4, enrolments, types, today
):
    """Taking the register is a teacher's core daily task."""
    response = teacher_client.post(
        reverse("v1:attendance:mark-register"),
        {
            "academic_year": year.id,
            "class_section": grade4.id,
            "date": str(today),
            "entries": [
                {"enrolment": enrolments[0].id, "attendance_type": types["present"].id}
            ],
        },
        format="json",
    )
    assert response.status_code == 200


@pytest.mark.django_db
def test_teacher_cannot_mark_staff_attendance(teacher_client, staff_member, types, today):
    response = teacher_client.post(
        reverse("v1:attendance:mark-staff-register"),
        {
            "date": str(today),
            "entries": [
                {"staff": staff_member.id, "attendance_type": types["present"].id}
            ],
        },
        format="json",
    )
    assert response.status_code == 403


@pytest.mark.django_db
def test_cashier_cannot_read_attendance(db, seeded, enrolments):
    from rest_framework.test import APIClient

    from apps.accounts.models import Role, User

    user = User.objects.create_user(username="cash", password="x")
    user.roles.add(Role.objects.get(code="cashier"))
    client = APIClient()
    client.force_authenticate(user=user)

    assert client.get(reverse("v1:attendance:learner-mark-list")).status_code == 403


@pytest.mark.django_db
def test_anonymous_access_is_refused():
    from rest_framework.test import APIClient

    response = APIClient().get(reverse("v1:attendance:learner-mark-list"))
    assert response.status_code in (401, 403)
    assert "error" in response.data
