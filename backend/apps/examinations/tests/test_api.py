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
@pytest.mark.parametrize("value", ["false", "true", "", None, 0, 1])
def test_publication_rejects_non_boolean_input_without_releasing_exam(admin_client, exam, value):
    url = reverse("v1:examinations:exam-publish", args=[exam.id])
    response = admin_client.post(url, {"is_published": value}, format="json")
    assert response.status_code == 400
    assert response.data["error"]["code"] == "validation_error"
    exam.refresh_from_db()
    assert exam.is_published is False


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
    from apps.academics.models import SubjectAllocation
    SubjectAllocation.objects.create(teacher=teacher_client.handler._force_user,
        academic_year=paper.exam.academic_year, class_section=paper.class_section, subject=paper.subject)
    response = teacher_client.post(
        reverse("v1:examinations:paper-record-marks", args=[paper.id]),
        {"entries": [{"enrolment": enrolments[0].id, "marks_obtained": "60"}]},
        format="json",
    )
    assert response.status_code == 200


@pytest.mark.django_db
def test_marks_require_matching_active_allocation_and_admin_can_access(teacher_client, admin_client, paper, paper_out_of_50, enrolments):
    from apps.academics.models import SubjectAllocation
    from apps.examinations.models import ExamResult

    teacher = teacher_client.handler._force_user
    allocation = SubjectAllocation.objects.create(teacher=teacher, academic_year=paper.exam.academic_year,
        class_section=paper.class_section, subject=paper.subject)
    permitted_sheet = reverse("v1:examinations:paper-marks-sheet", args=[paper.pk])
    denied_sheet = reverse("v1:examinations:paper-marks-sheet", args=[paper_out_of_50.pk])
    denied_write = reverse("v1:examinations:paper-record-marks", args=[paper_out_of_50.pk])
    entry = {"entries": [{"enrolment": enrolments[0].pk, "marks_obtained": "20"}]}
    assert teacher_client.get(permitted_sheet).status_code == 200
    assert teacher_client.get(denied_sheet).status_code == 403
    assert teacher_client.post(denied_write, entry, format="json").status_code == 403
    assert admin_client.post(denied_write, entry, format="json").status_code == 200
    ExamResult.objects.create(paper=paper, enrolment=enrolments[0], marks_obtained="30")
    rows = teacher_client.get(reverse("v1:examinations:result-list")).data["results"]
    assert {row["paper"] for row in rows} == {paper.pk}
    allocation.is_active = False
    allocation.save(update_fields=["is_active"])
    assert teacher_client.get(permitted_sheet).status_code == 403
    assert teacher_client.get(reverse("v1:examinations:result-list")).data["results"] == []


@pytest.mark.django_db
def test_marks_allocation_must_match_year_and_class(teacher_client, paper):
    from datetime import date
    from apps.academics.models import ClassSection, Section, SubjectAllocation
    from apps.schoolsettings.models import AcademicYear

    other_year = AcademicYear.objects.create(name="Synthetic next year", start_date=date(2027, 1, 1), end_date=date(2027, 12, 31))
    other_section = ClassSection.objects.create(class_level=paper.class_section.class_level, section=Section.objects.create(name="Synthetic B"))
    allocation = SubjectAllocation.objects.create(teacher=teacher_client.handler._force_user,
        academic_year=other_year, class_section=paper.class_section, subject=paper.subject)
    url = reverse("v1:examinations:paper-marks-sheet", args=[paper.pk])
    assert teacher_client.get(url).status_code == 403
    allocation.academic_year = paper.exam.academic_year
    allocation.class_section = other_section
    allocation.save(update_fields=["academic_year", "class_section"])
    assert teacher_client.get(url).status_code == 403


@pytest.mark.django_db
def test_marks_service_refuses_user_without_mark_permission(paper, enrolments):
    from apps.academics.models import SubjectAllocation
    from apps.accounts.models import User
    from apps.examinations.services import marks_service

    user = User.objects.create_user(username="synthetic_no_mark_permission", password="x")
    SubjectAllocation.objects.create(teacher=user, academic_year=paper.exam.academic_year,
        class_section=paper.class_section, subject=paper.subject)
    with pytest.raises(marks_service.ExaminationError) as exc:
        marks_service.record_marks(paper=paper, user=user,
            entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "20"}])
    assert exc.value.code == "paper_not_allocated"


@pytest.mark.django_db
def test_marks_service_refuses_deactivated_allocated_teacher(teacher_client, paper, enrolments):
    from apps.academics.models import SubjectAllocation
    from apps.examinations.services import marks_service

    user = teacher_client.handler._force_user
    SubjectAllocation.objects.create(teacher=user, academic_year=paper.exam.academic_year,
        class_section=paper.class_section, subject=paper.subject)
    user.is_active = False
    with pytest.raises(marks_service.ExaminationError):
        marks_service.record_marks(paper=paper, user=user,
            entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "20"}])


@pytest.mark.django_db
def test_anonymous_user_cannot_list_results():
    from rest_framework.test import APIClient
    response = APIClient().get(reverse("v1:examinations:result-list"))
    assert response.status_code in (401, 403)


@pytest.mark.django_db
def test_full_class_reports_require_class_teacher_or_exam_approval(teacher_client, admin_client, exam, paper, enrolments):
    from apps.academics.models import ClassTeacher, SubjectAllocation

    teacher = teacher_client.handler._force_user
    SubjectAllocation.objects.create(teacher=teacher, academic_year=exam.academic_year,
        class_section=paper.class_section, subject=paper.subject)
    results = reverse("v1:examinations:exam-results", args=[exam.pk])
    card = reverse("v1:examinations:report-card")
    results_query = {"class_section": paper.class_section_id}
    card_query = {"enrolment": enrolments[0].pk, "exam": exam.pk}
    assert teacher_client.get(results, results_query).status_code == 403
    assert teacher_client.get(card, card_query).status_code == 403
    assert admin_client.get(results, results_query).status_code == 200
    ClassTeacher.objects.create(teacher=teacher, academic_year=exam.academic_year, class_section=paper.class_section)
    assert teacher_client.get(results, results_query).status_code == 200
    exam.is_published = True
    exam.save(update_fields=["is_published"])
    assert teacher_client.get(card, card_query).status_code == 200


@pytest.mark.django_db
def test_report_card_refuses_an_enrolment_from_a_different_year(teacher_client, admin_client, exam, paper, enrolments):
    from datetime import date
    from apps.academics.models import ClassTeacher
    from apps.examinations.services import marks_service
    from apps.schoolsettings.models import AcademicYear

    other_year = AcademicYear.objects.create(name="Another synthetic year", start_date=date(2027, 1, 1), end_date=date(2027, 12, 31))
    enrolment = enrolments[0]
    enrolment.academic_year = other_year
    enrolment.save(update_fields=["academic_year"])
    ClassTeacher.objects.create(teacher=teacher_client.handler._force_user,
        academic_year=exam.academic_year, class_section=paper.class_section)
    url = reverse("v1:examinations:report-card")
    query = {"enrolment": enrolment.pk, "exam": exam.pk}
    assert teacher_client.get(url, query).status_code == 404
    assert admin_client.get(url, query).status_code == 404
    with pytest.raises(marks_service.ExaminationError) as exc:
        marks_service.report_card(enrolment=enrolment, exam=exam)
    assert exc.value.code == "exam_year_mismatch"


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
