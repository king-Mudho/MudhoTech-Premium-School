"""Synthetic teacher-to-family report-card journey across API boundaries."""
from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.learners.models import Guardian, LearnerGuardian


@pytest.mark.django_db
def test_published_marks_are_available_only_to_the_linked_family(
    exam, paper, paper_out_of_50, enrolments, scale,
):
    student_user = User.objects.create_user(username="synthetic_report_student", password="Test-Password-42", user_type="learner")
    other_user = User.objects.create_user(username="synthetic_report_other", password="Test-Password-42", user_type="learner")
    guardian_user = User.objects.create_user(username="synthetic_report_guardian", password="Test-Password-42", user_type="guardian")
    teacher_user = User.objects.create_user(username="synthetic_report_teacher", password="Test-Password-42")
    teacher_user.roles.add(Role.objects.get(code="teacher"))
    from apps.academics.models import SubjectAllocation
    for allocated_paper in (paper, paper_out_of_50):
        SubjectAllocation.objects.create(teacher=teacher_user, academic_year=exam.academic_year,
            class_section=allocated_paper.class_section, subject=allocated_paper.subject)
    admin_user = User.objects.create_user(username="synthetic_report_admin", password="Test-Password-42")
    admin_user.roles.add(Role.objects.get(code="admin"))
    learner = enrolments[0].learner
    learner.user = student_user
    learner.save(update_fields=["user"])
    other = enrolments[1].learner
    other.user = other_user
    other.save(update_fields=["user"])
    guardian = Guardian.objects.create(user=guardian_user, first_name="Synthetic", last_name="Guardian")
    LearnerGuardian.objects.create(guardian=guardian, learner=learner)

    def signed_in(user):
        client = APIClient()
        response = client.post(reverse("v1:accounts:login"), {"username": user.username, "password": "Test-Password-42"}, format="json")
        assert response.status_code == 200
        return client

    student, other_student, parent = map(signed_in, (student_user, other_user, guardian_user))
    teacher_client, admin_client = map(signed_in, (teacher_user, admin_user))
    for exam_paper, mark in ((paper, "80"), (paper_out_of_50, "35")):
        response = teacher_client.post(reverse("v1:examinations:paper-record-marks", args=[exam_paper.pk]),
            {"entries": [{"enrolment": enrolments[0].pk, "marks_obtained": mark}]}, format="json")
        assert response.status_code == 200

    card_url = reverse("v1:core:personal-report-card", kwargs={"pk": learner.pk, "exam_id": exam.pk})
    assert student.get(card_url).status_code == 404
    assert parent.get(card_url).status_code == 404

    assert teacher_client.post(reverse("v1:examinations:exam-publish", args=[exam.pk]), {"is_published": True}, format="json").status_code == 403
    assert admin_client.post(reverse("v1:examinations:exam-publish", args=[exam.pk]), {"is_published": True}, format="json").status_code == 200

    for client in (student, parent):
        card = client.get(card_url)
        assert card.status_code == 200
        assert card.data["admission_no"] == learner.admission_no
        assert Decimal(card.data["overall_percentage"]) == Decimal("76.67")
        assert {row["subject"] for row in card.data["subjects"]} == {"MATHEMATICS", "ENGLISH"}
    assert other_student.get(card_url).status_code == 404
    assert APIClient().get(card_url).status_code in (401, 403)

    assert admin_client.post(reverse("v1:examinations:exam-publish", args=[exam.pk]), {"is_published": False}, format="json").status_code == 200
    assert student.get(card_url).status_code == 404
    assert parent.get(card_url).status_code == 404


@pytest.mark.django_db
def test_exam_editor_without_approval_cannot_publish_via_patch(exam):
    from apps.accounts.models import PermissionModule, Role, RolePermission

    role = Role.objects.create(code="synthetic_exam_editor", name="Synthetic exam editor")
    RolePermission.objects.create(role=role, module=PermissionModule.objects.get(code="examinations.exam"),
                                  can_view=True, can_change=True, can_approve=False)
    user = User.objects.create_user(username="synthetic_exam_editor", password="Test-Password-42")
    user.roles.add(role)
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.patch(reverse("v1:examinations:exam-detail", args=[exam.pk]), {"is_published": True}, format="json")
    assert response.status_code == 403
    exam.refresh_from_db()
    assert exam.is_published is False


@pytest.mark.django_db
def test_exam_publication_requires_approval_during_create_and_update(exam, admin_client):
    from apps.accounts.models import PermissionModule, Role, RolePermission

    role = Role.objects.create(code="synthetic_exam_writer", name="Synthetic exam writer")
    RolePermission.objects.create(role=role, module=PermissionModule.objects.get(code="examinations.exam"),
                                  can_view=True, can_add=True, can_change=True, can_approve=False)
    user = User.objects.create_user(username="synthetic_exam_writer", password="Test-Password-42")
    user.roles.add(role)
    client = APIClient()
    client.force_authenticate(user=user)
    url = reverse("v1:examinations:exam-list")
    data = {"academic_year": exam.academic_year_id, "name": "Synthetic draft"}
    assert client.post(url, {**data, "is_published": True}, format="json").status_code == 403
    draft = client.post(url, {**data, "is_published": False}, format="json")
    assert draft.status_code == 201 and draft.data["is_published"] is False
    detail = reverse("v1:examinations:exam-detail", args=[draft.data["id"]])
    assert client.patch(detail, {"name": "Updated draft"}, format="json").status_code == 200
    assert client.patch(detail, {"is_published": False}, format="json").status_code == 403
    assert client.post(reverse("v1:examinations:exam-publish", args=[draft.data["id"]]), {"is_published": True}, format="json").status_code == 403
    assert admin_client.patch(detail, {"is_published": True}, format="json").status_code == 200
    assert client.patch(detail, {"is_published": False}, format="json").status_code == 403


@pytest.mark.django_db
def test_ordinary_exam_edit_preserves_a_newer_publication_state(exam, admin_client, monkeypatch):
    from apps.examinations.models import Exam
    from apps.examinations.serializers import ExamSerializer

    original_validate = ExamSerializer.validate
    def publish_after_validation(serializer, attrs):
        result = original_validate(serializer, attrs)
        # Simulate an approved publication after this request read its object.
        Exam.objects.filter(pk=exam.pk).update(is_published=True)
        return result

    monkeypatch.setattr(ExamSerializer, "validate", publish_after_validation)
    response = admin_client.patch(reverse("v1:examinations:exam-detail", args=[exam.pk]),
                                  {"name": "Edited exam"}, format="json")
    assert response.status_code == 200
    exam.refresh_from_db()
    assert exam.name == "Edited exam" and exam.is_published is True
