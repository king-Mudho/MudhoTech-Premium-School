"""Examination API: papers, marks entry, publishing, report cards, permissions."""

from decimal import Decimal

import pytest
from django.urls import reverse

from apps.examinations.models import ExamResult


@pytest.mark.django_db
def test_create_exam(admin_client, year, term):
    response = admin_client.post(
        reverse("v1:examinations:exam-list"),
        {"academic_year": year.id, "term": term.id, "name": "Mid Term"},
        format="json",
    )
    assert response.status_code == 201
    assert response.data["is_published"] is False


@pytest.mark.django_db
def test_exam_term_must_match_year(admin_client, year, db):
    from datetime import date as d

    from apps.schoolsettings.models import AcademicTerm, AcademicYear

    other = AcademicYear.objects.create(
        name="2027", start_date=d(2027, 1, 4), end_date=d(2027, 12, 3)
    )
    foreign_term = AcademicTerm.objects.create(
        year=other, name="Term 1", sequence=1,
        start_date=d(2027, 1, 4), end_date=d(2027, 4, 1),
    )
    response = admin_client.post(
        reverse("v1:examinations:exam-list"),
        {"academic_year": year.id, "term": foreign_term.id, "name": "Mismatch"},
        format="json",
    )
    assert response.status_code == 400
    assert "term" in response.data["error"]["details"]


@pytest.mark.django_db
def test_paper_rejects_pass_mark_above_full_mark(admin_client, exam, grade4, maths):
    response = admin_client.post(
        reverse("v1:examinations:paper-list"),
        {
            "exam": exam.id,
            "class_section": grade4.id,
            "subject": maths.id,
            "full_marks": "50.00",
            "pass_marks": "60.00",
        },
        format="json",
    )
    assert response.status_code == 400
    assert "pass_marks" in response.data["error"]["details"]


@pytest.mark.django_db
def test_marks_sheet_endpoint(admin_client, paper, enrolments):
    response = admin_client.get(
        reverse("v1:examinations:paper-marks-sheet", args=[paper.id])
    )
    assert response.status_code == 200
    assert len(response.data) == 3
    assert response.data[0]["marked"] is False


@pytest.mark.django_db
def test_record_marks_endpoint(admin_client, paper, enrolments):
    response = admin_client.post(
        reverse("v1:examinations:paper-record-marks", args=[paper.id]),
        {
            "entries": [
                {"enrolment": enrolments[0].id, "marks_obtained": "72.50"},
                {"enrolment": enrolments[1].id, "was_present": False},
            ]
        },
        format="json",
    )
    assert response.status_code == 200
    assert response.data["created"] == 2

    absent = ExamResult.objects.get(enrolment=enrolments[1])
    assert absent.marks_obtained is None


@pytest.mark.django_db
def test_marks_above_full_mark_return_409(admin_client, paper, enrolments):
    """BR-EXM-003 at the API boundary."""
    response = admin_client.post(
        reverse("v1:examinations:paper-record-marks", args=[paper.id]),
        {"entries": [{"enrolment": enrolments[0].id, "marks_obtained": "150"}]},
        format="json",
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "marks_exceed_full"


@pytest.mark.django_db
def test_duplicate_learner_in_payload_rejected(admin_client, paper, enrolments):
    response = admin_client.post(
        reverse("v1:examinations:paper-record-marks", args=[paper.id]),
        {
            "entries": [
                {"enrolment": enrolments[0].id, "marks_obtained": "10"},
                {"enrolment": enrolments[0].id, "marks_obtained": "20"},
            ]
        },
        format="json",
    )
    assert response.status_code == 400
    assert "entries" in response.data["error"]["details"]


@pytest.mark.django_db
def test_publish_exam(admin_client, exam):
    response = admin_client.post(
        reverse("v1:examinations:exam-publish", args=[exam.id]),
        {"is_published": True},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["is_published"] is True


@pytest.mark.django_db
def test_report_card_requires_publication(admin_client, exam, paper, enrolments):
    admin_client.post(
        reverse("v1:examinations:paper-record-marks", args=[paper.id]),
        {"entries": [{"enrolment": enrolments[0].id, "marks_obtained": "70"}]},
        format="json",
    )
    blocked = admin_client.get(
        reverse("v1:examinations:report-card"),
        {"enrolment": enrolments[0].id, "exam": exam.id},
    )
    assert blocked.status_code == 409
    assert blocked.data["error"]["code"] == "exam_not_published"

    admin_client.post(
        reverse("v1:examinations:exam-publish", args=[exam.id]),
        {"is_published": True},
        format="json",
    )
    card = admin_client.get(
        reverse("v1:examinations:report-card"),
        {"enrolment": enrolments[0].id, "exam": exam.id},
    )
    assert card.status_code == 200
    assert card.data["overall_percentage"] == "70.00"


@pytest.mark.django_db
def test_report_card_requires_parameters(admin_client):
    response = admin_client.get(reverse("v1:examinations:report-card"))
    assert response.status_code == 400
    assert response.data["error"]["code"] == "missing_parameter"


@pytest.mark.django_db
def test_class_results_and_csv(admin_client, exam, paper, enrolments, scale, grade4):
    admin_client.post(
        reverse("v1:examinations:paper-record-marks", args=[paper.id]),
        {
            "entries": [
                {"enrolment": enrolments[0].id, "marks_obtained": "55"},
                {"enrolment": enrolments[1].id, "marks_obtained": "90"},
            ]
        },
        format="json",
    )

    json_response = admin_client.get(
        reverse("v1:examinations:exam-results", args=[exam.id]),
        {"class_section": grade4.id},
    )
    assert json_response.status_code == 200
    assert json_response.data[0]["position"] == 1
    assert json_response.data[0]["grade"] == "A"

    csv_response = admin_client.get(
        reverse("v1:examinations:exam-results", args=[exam.id]),
        {"class_section": grade4.id, "export": "csv"},
    )
    assert csv_response.status_code == 200
    assert csv_response["Content-Type"] == "text/csv"
    assert "Position" in csv_response.content.decode()


@pytest.mark.django_db
def test_results_requires_class_section(admin_client, exam):
    response = admin_client.get(reverse("v1:examinations:exam-results", args=[exam.id]))
    assert response.status_code == 400
    assert response.data["error"]["code"] == "missing_parameter"


@pytest.mark.django_db
def test_lists_are_paginated(admin_client, exam, paper):
    for url in ("v1:examinations:exam-list", "v1:examinations:paper-list"):
        response = admin_client.get(reverse(url))
        assert response.status_code == 200
        for key in ("count", "page", "page_size", "total_pages", "results"):
            assert key in response.data


# ---------------------------------------------------------------- permissions


@pytest.mark.django_db
def test_teacher_can_enter_marks(teacher_client, paper, enrolments):
    """Entering marks is a teacher's core task."""
    response = teacher_client.post(
        reverse("v1:examinations:paper-record-marks", args=[paper.id]),
        {"entries": [{"enrolment": enrolments[0].id, "marks_obtained": "60"}]},
        format="json",
    )
    assert response.status_code == 200


@pytest.mark.django_db
def test_teacher_cannot_publish_an_exam(teacher_client, exam):
    """Publishing is approval-grade; a teacher holds view only on exams."""
    response = teacher_client.post(
        reverse("v1:examinations:exam-publish", args=[exam.id]),
        {"is_published": True},
        format="json",
    )
    assert response.status_code == 403


@pytest.mark.django_db
def test_cashier_cannot_read_exams(db, seeded, exam):
    from rest_framework.test import APIClient

    from apps.accounts.models import Role, User

    user = User.objects.create_user(username="cash", password="x")
    user.roles.add(Role.objects.get(code="cashier"))
    client = APIClient()
    client.force_authenticate(user=user)

    assert client.get(reverse("v1:examinations:exam-list")).status_code == 403


@pytest.mark.django_db
def test_anonymous_access_is_refused():
    from rest_framework.test import APIClient

    response = APIClient().get(reverse("v1:examinations:exam-list"))
    assert response.status_code in (401, 403)
    assert "error" in response.data
