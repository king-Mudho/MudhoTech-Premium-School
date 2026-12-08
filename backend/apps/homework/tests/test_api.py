"""Homework API: assignment, evaluation, report, permissions."""

from datetime import date, timedelta

import pytest
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.homework.models import HomeworkEvaluation


@pytest.mark.django_db
def test_assign_homework(admin_client, year, grade4, maths, allocation):
    response = admin_client.post(
        reverse("v1:homework:homework-list"),
        {
            "academic_year": year.id,
            "class_section": grade4.id,
            "subject": maths.id,
            "title": "Fractions",
            "description": "Exercises 1 to 10",
            "due_on": str(date.today() + timedelta(days=3)),
        },
        format="json",
    )
    assert response.status_code == 201
    assert response.data["subject_name"] == "MATHEMATICS"
    assert response.data["is_overdue"] is False


@pytest.mark.django_db
def test_homework_attachment_upload_and_authorized_download(admin_client, year, grade4, maths, allocation):
    response = admin_client.post(reverse("v1:homework:homework-list"), {
        "academic_year": year.pk, "class_section": grade4.pk, "subject": maths.pk,
        "title": "Worksheet", "due_on": str(date.today() + timedelta(days=3)),
        "attachment": SimpleUploadedFile("worksheet.pdf", b"test worksheet", content_type="application/pdf"),
    }, format="multipart")
    assert response.status_code == 201, response.data
    url = reverse("v1:homework:homework-download-attachment", args=[response.data["id"]])
    assert APIClient().get(url).status_code in (401, 403)
    downloaded = admin_client.get(url)
    assert downloaded.status_code == 200
    assert b"".join(downloaded.streaming_content) == b"test worksheet"
    assert "attachment" in downloaded["Content-Disposition"]


@pytest.mark.django_db
def test_homework_rejects_disallowed_attachment(admin_client, year, grade4, maths, allocation):
    response = admin_client.post(reverse("v1:homework:homework-list"), {
        "academic_year": year.pk, "class_section": grade4.pk, "subject": maths.pk,
        "title": "Bad file", "due_on": str(date.today() + timedelta(days=3)),
        "attachment": SimpleUploadedFile("program.exe", b"not executable"),
    }, format="multipart")
    assert response.status_code == 400
    assert "attachment" in response.data["error"]["details"]


@pytest.mark.django_db
def test_assigning_an_unallocated_subject_returns_409(
    admin_client, year, grade4, shona
):
    response = admin_client.post(
        reverse("v1:homework:homework-list"),
        {
            "academic_year": year.id,
            "class_section": grade4.id,
            "subject": shona.id,
            "title": "Not taught",
            "due_on": str(date.today() + timedelta(days=3)),
        },
        format="json",
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "subject_not_allocated"


@pytest.mark.django_db
def test_backwards_dates_rejected(admin_client, year, grade4, maths, allocation):
    response = admin_client.post(
        reverse("v1:homework:homework-list"),
        {
            "academic_year": year.id,
            "class_section": grade4.id,
            "subject": maths.id,
            "title": "Backwards",
            "assigned_on": str(date.today()),
            "due_on": str(date.today() - timedelta(days=1)),
        },
        format="json",
    )
    assert response.status_code == 400
    assert "due_on" in response.data["error"]["details"]


@pytest.mark.django_db
def test_evaluation_sheet_endpoint(admin_client, homework, enrolments):
    response = admin_client.get(
        reverse("v1:homework:homework-evaluations", args=[homework.id])
    )
    assert response.status_code == 200
    assert len(response.data) == 3
    assert response.data[0]["evaluated"] is False


@pytest.mark.django_db
def test_evaluate_endpoint(admin_client, homework, enrolments):
    response = admin_client.post(
        reverse("v1:homework:homework-evaluate", args=[homework.id]),
        {
            "entries": [
                {"enrolment": enrolments[0].id, "status": "complete"},
                {"enrolment": enrolments[1].id, "status": "incomplete"},
            ]
        },
        format="json",
    )
    assert response.status_code == 200
    assert response.data["created"] == 2
    assert HomeworkEvaluation.objects.count() == 2


@pytest.mark.django_db
def test_evaluating_twice_updates(admin_client, homework, enrolments):
    payload = {"entries": [{"enrolment": enrolments[0].id, "status": "complete"}]}
    url = reverse("v1:homework:homework-evaluate", args=[homework.id])
    admin_client.post(url, payload, format="json")
    again = admin_client.post(url, payload, format="json")
    assert again.data["updated"] == 1
    assert HomeworkEvaluation.objects.count() == 1


@pytest.mark.django_db
def test_invalid_status_is_rejected(admin_client, homework, enrolments):
    """BR-HW-004 at the API boundary — legacy accepted any string."""
    response = admin_client.post(
        reverse("v1:homework:homework-evaluate", args=[homework.id]),
        {"entries": [{"enrolment": enrolments[0].id, "status": "sort-of-done"}]},
        format="json",
    )
    assert response.status_code == 400
    assert response.data["error"]["code"] == "validation_error"


@pytest.mark.django_db
def test_duplicate_learner_in_payload_rejected(admin_client, homework, enrolments):
    response = admin_client.post(
        reverse("v1:homework:homework-evaluate", args=[homework.id]),
        {
            "entries": [
                {"enrolment": enrolments[0].id, "status": "complete"},
                {"enrolment": enrolments[0].id, "status": "incomplete"},
            ]
        },
        format="json",
    )
    assert response.status_code == 400
    assert "entries" in response.data["error"]["details"]


@pytest.mark.django_db
def test_homework_list_is_paginated_and_filterable(admin_client, homework, grade4):
    response = admin_client.get(reverse("v1:homework:homework-list"))
    assert response.status_code == 200
    for key in ("count", "page", "page_size", "total_pages", "results"):
        assert key in response.data

    filtered = admin_client.get(
        reverse("v1:homework:homework-list"), {"class_section": grade4.id}
    )
    assert filtered.data["count"] == 1

    searched = admin_client.get(
        reverse("v1:homework:homework-list"), {"search": "Fractions"}
    )
    assert searched.data["count"] == 1


@pytest.mark.django_db
def test_report_endpoint_and_csv(admin_client, homework, enrolments, year):
    admin_client.post(
        reverse("v1:homework:homework-evaluate", args=[homework.id]),
        {"entries": [{"enrolment": enrolments[0].id, "status": "complete"}]},
        format="json",
    )

    json_response = admin_client.get(
        reverse("v1:homework:report"), {"academic_year": year.id}
    )
    assert json_response.status_code == 200
    assert json_response.data[0]["complete"] == 1

    csv_response = admin_client.get(
        reverse("v1:homework:report"), {"academic_year": year.id, "export": "csv"}
    )
    assert csv_response.status_code == 200
    assert csv_response["Content-Type"] == "text/csv"
    assert "Completion %" in csv_response.content.decode()


@pytest.mark.django_db
def test_report_requires_academic_year(admin_client):
    response = admin_client.get(reverse("v1:homework:report"))
    assert response.status_code == 400
    assert response.data["error"]["code"] == "missing_parameter"


# ---------------------------------------------------------------- permissions


@pytest.mark.django_db
def test_teacher_can_assign_and_evaluate(
    teacher_client, year, grade4, maths, allocation, enrolments
):
    """Setting and marking homework is a teacher's core task."""
    created = teacher_client.post(
        reverse("v1:homework:homework-list"),
        {
            "academic_year": year.id,
            "class_section": grade4.id,
            "subject": maths.id,
            "title": "Teacher-set",
            "due_on": str(date.today() + timedelta(days=2)),
        },
        format="json",
    )
    assert created.status_code == 201

    evaluated = teacher_client.post(
        reverse("v1:homework:homework-evaluate", args=[created.data["id"]]),
        {"entries": [{"enrolment": enrolments[0].id, "status": "complete"}]},
        format="json",
    )
    assert evaluated.status_code == 200


@pytest.mark.django_db
def test_cashier_cannot_read_homework(db, seeded, homework):
    from rest_framework.test import APIClient

    from apps.accounts.models import Role, User

    user = User.objects.create_user(username="cash", password="x")
    user.roles.add(Role.objects.get(code="cashier"))
    client = APIClient()
    client.force_authenticate(user=user)

    assert client.get(reverse("v1:homework:homework-list")).status_code == 403


@pytest.mark.django_db
def test_anonymous_access_is_refused():
    from rest_framework.test import APIClient

    response = APIClient().get(reverse("v1:homework:homework-list"))
    assert response.status_code in (401, 403)
    assert "error" in response.data


# --------------------------------------------------- audit 2026-12-07 (D-047..D-051)


@pytest.fixture
def other_teacher_client(db, seeded):
    """A teacher with no allocation in Grade 4."""
    from apps.accounts.models import Role
    from apps.staff.services import staff_service

    other = staff_service.onboard_staff(first_name="Chipo", last_name="Dube")
    other.user.roles.add(Role.objects.get(code="teacher"))
    client = APIClient()
    client.force_authenticate(user=other.user)
    return client


@pytest.mark.django_db
def test_an_administrator_can_review_submissions(admin_client, homework):
    """
    D-047, BR-HW-008. Reviewing any class's submissions needs `approve` on
    homework evaluation, which nobody could hold: the module did not support
    it, so only superusers could open them.
    """
    response = admin_client.get(reverse("v1:homework:submissions", kwargs={"pk": homework.pk}))
    assert response.status_code == 200


@pytest.mark.django_db
def test_a_teacher_sets_and_marks_only_their_own_classes(
    other_teacher_client, homework, enrolments, year, grade4, maths
):
    """
    D-048, BR-HW-007. Reviewing submissions was limited to the subject's
    teacher; setting, editing and marking homework were not.
    """
    created = other_teacher_client.post(
        reverse("v1:homework:homework-list"),
        {
            "academic_year": year.id, "class_section": grade4.id, "subject": maths.id,
            "title": "Not mine", "due_on": str(date.today() + timedelta(days=2)),
        },
        format="json",
    )
    assert created.status_code == 403
    assert created.data["error"]["code"] == "not_your_class"

    edited = other_teacher_client.patch(
        reverse("v1:homework:homework-detail", args=[homework.id]), {"title": "X"}, format="json"
    )
    assert edited.status_code == 403

    marked = other_teacher_client.post(
        reverse("v1:homework:homework-evaluate", args=[homework.id]),
        {"entries": [{"enrolment": enrolments[0].id, "status": "complete"}]},
        format="json",
    )
    assert marked.status_code == 403
    assert not HomeworkEvaluation.objects.exists()


@pytest.mark.django_db
def test_marked_homework_cannot_move_class(admin_client, homework, enrolments, shona, grade4, year):
    """
    D-049, BR-HW-006. An edit could move homework to a subject the class is
    not taught, and move marked homework away from the learners it was marked for.
    """
    url = reverse("v1:homework:homework-detail", args=[homework.id])
    unallocated = admin_client.patch(url, {"subject": shona.id}, format="json")
    assert unallocated.status_code == 409
    assert unallocated.data["error"]["code"] == "subject_not_allocated"

    from apps.academics.models import ClassSection, Section, SubjectAllocation

    grade4b = ClassSection.objects.create(
        class_level=grade4.class_level, section=Section.objects.create(name="B")
    )
    SubjectAllocation.objects.create(
        academic_year=year, class_section=grade4b, subject=homework.subject, teacher=homework.assigned_by.user
    )
    admin_client.post(
        reverse("v1:homework:homework-evaluate", args=[homework.id]),
        {"entries": [{"enrolment": enrolments[0].id, "status": "complete"}]},
        format="json",
    )
    moved = admin_client.patch(url, {"class_section": grade4b.id}, format="json")
    assert moved.status_code == 409
    assert moved.data["error"]["code"] == "homework_has_work"


@pytest.mark.django_db
def test_a_withdrawn_learner_is_not_marked(admin_client, homework, enrolments):
    """D-050, BR-HW-005. The sheet left withdrawn learners out; saving still took them."""
    learner = enrolments[0].learner
    learner.is_active = False
    learner.save(update_fields=["is_active"])
    response = admin_client.post(
        reverse("v1:homework:homework-evaluate", args=[homework.id]),
        {"entries": [{"enrolment": enrolments[0].id, "status": "complete"}]},
        format="json",
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "learner_not_in_class"


@pytest.mark.django_db
def test_the_report_refuses_a_malformed_date(admin_client, year):
    """D-051. A malformed date failed with a server error."""
    response = admin_client.get(
        reverse("v1:homework:report"), {"academic_year": year.id, "date_from": "31/12/2026"}
    )
    assert response.status_code == 400
    assert response.data["error"]["code"] == "invalid_date"
