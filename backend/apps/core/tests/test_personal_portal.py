from datetime import date, time
from decimal import Decimal

import pytest
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.academics.models import ClassLevel, ClassSection, Section, Subject, SubjectAllocation, TimetableSlot
from apps.attendance.models import AttendanceType, LearnerAttendance
from apps.examinations.models import Exam, ExamPaper, ExamResult
from apps.homework.models import Homework
from apps.learners.models import Enrolment, Guardian, Learner, LearnerGuardian
from apps.schoolsettings.models import AcademicTerm, AcademicYear

pytestmark = pytest.mark.django_db


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def school_data():
    year = AcademicYear.objects.create(name="Current", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31), is_current=True)
    level = ClassLevel.objects.create(name="Grade 1", sequence=1)
    section = ClassSection.objects.create(class_level=level, section=Section.objects.create(name="A"))
    subject = Subject.objects.create(name="Maths", code="MATH")
    alice_user = User.objects.create_user(username="alice", password="password", user_type="learner")
    bob_user = User.objects.create_user(username="bob", password="password", user_type="learner")
    alice = Learner.objects.create(user=alice_user, admission_no="A", first_name="Alice", last_name="Example", gender="female")
    bob = Learner.objects.create(user=bob_user, admission_no="B", first_name="Bob", last_name="Example", gender="male")
    a_enrol = Enrolment.objects.create(learner=alice, academic_year=year, class_section=section)
    b_enrol = Enrolment.objects.create(learner=bob, academic_year=year, class_section=section)
    Homework.objects.create(academic_year=year, class_section=section, subject=subject, title="Practice", assigned_on=date(2026, 1, 1), due_on=date(2026, 1, 2))
    attendance_type, _ = AttendanceType.objects.get_or_create(code="present", defaults={"name": "Present", "short_code": "P"})
    LearnerAttendance.objects.create(enrolment=a_enrol, date=date(2026, 1, 2), attendance_type=attendance_type)
    published = Exam.objects.create(academic_year=year, name="Released", is_published=True)
    private = Exam.objects.create(academic_year=year, name="Unreleased", is_published=False)
    for exam in (published, private):
        paper = ExamPaper.objects.create(exam=exam, class_section=section, subject=subject)
        ExamResult.objects.create(paper=paper, enrolment=a_enrol, marks_obtained=70)
        ExamResult.objects.create(paper=paper, enrolment=b_enrol, marks_obtained=42)
    parent_user = User.objects.create_user(username="parent", password="password", user_type="guardian")
    parent = Guardian.objects.create(user=parent_user, first_name="Parent", last_name="Example")
    LearnerGuardian.objects.create(guardian=parent, learner=alice)
    return alice_user, bob_user, parent_user, parent


def test_personal_portal_rejects_anonymous_and_staff():
    url = reverse("v1:core:personal-portal")
    assert APIClient().get(url).status_code in (401, 403)
    staff = User.objects.create_user(username="staff", password="password", user_type="staff")
    assert client_for(staff).get(url).status_code == 403


def test_learner_sees_only_own_current_data_and_released_results(school_data):
    alice, bob, _, _ = school_data
    data = client_for(alice).get(reverse("v1:core:personal-portal")).data
    assert [row["name"] for row in data["learners"]] == ["Alice Example"]
    entry = data["learners"][0]
    assert entry["class_name"] == "Grade 1 A"
    assert entry["homework"][0]["title"] == "Practice"
    assert entry["attendance"][0]["status"] == "Present"
    assert [(row["exam"], row["mark"]) for row in entry["results"]] == [("Released", "70.00")]
    assert "Bob" not in str(data) and "42.00" not in str(data) and "Unreleased" not in str(data)
    assert client_for(bob).get(reverse("v1:core:personal-portal")).data["learners"][0]["name"] == "Bob Example"


def test_guardian_sees_linked_children_and_inactive_guardian_loses_access(school_data):
    _, _, parent_user, parent = school_data
    url = reverse("v1:core:personal-portal")
    assert [row["name"] for row in client_for(parent_user).get(url).data["learners"]] == ["Alice Example"]
    parent.is_active = False
    parent.save(update_fields=["is_active"])
    assert client_for(parent_user).get(url).data["learners"] == []


def test_unlinked_account_does_not_see_learners(school_data):
    user = User.objects.create_user(username="unlinked", password="password", user_type="learner")
    assert client_for(user).get(reverse("v1:core:personal-portal")).data == {"learners": []}


def test_homework_attachment_is_scoped_to_linked_current_enrolment(school_data, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    alice, bob, parent, _ = school_data
    homework = Homework.objects.get(title="Practice")
    homework.attachment.save("worksheet.txt", SimpleUploadedFile("worksheet.txt", b"demo worksheet"))
    url = reverse("v1:core:personal-homework-attachment", kwargs={"pk": homework.pk})
    for user in (alice, bob, parent):
        response = client_for(user).get(url)
        assert response.status_code == 200
        assert b"".join(response.streaming_content) == b"demo worksheet"
    unlinked = User.objects.create_user(username="unlinked_file", password="password", user_type="guardian")
    assert client_for(unlinked).get(url).status_code == 404
    other_section = ClassSection.objects.create(class_level=homework.class_section.class_level, section=Section.objects.create(name="B"))
    homework.class_section = other_section
    homework.save(update_fields=["class_section"])
    assert client_for(alice).get(url).status_code == 404
    homework.class_section = Enrolment.objects.get(learner__user=alice).class_section
    homework.assigned_on = date(2099, 1, 1)
    homework.due_on = date(2099, 1, 2)
    homework.save(update_fields=["class_section", "assigned_on", "due_on"])
    assert client_for(alice).get(url).status_code == 404
    homework.is_active = False
    homework.save(update_fields=["is_active"])
    assert client_for(alice).get(url).status_code == 404


def test_timetable_and_report_card_are_scoped_and_only_released(school_data):
    alice, bob, parent_user, parent = school_data
    enrolment = Enrolment.objects.get(learner__user=alice)
    teacher = User.objects.create_user(username="timetable_teacher", password="password", user_type="staff", first_name="Demo", last_name="Teacher")
    allocation = SubjectAllocation.objects.create(academic_year=enrolment.academic_year, class_section=enrolment.class_section,
                                                   subject=Subject.objects.get(code="MATH"), teacher=teacher)
    TimetableSlot.objects.create(allocation=allocation, day_of_week=1, start_time=time(8, 0), end_time=time(9, 0), room="Room A")
    url = reverse("v1:core:personal-learner", kwargs={"pk": enrolment.learner_id})
    data = client_for(parent_user).get(url).data
    assert data["timetable"][0]["subject"] == "Maths"
    assert data["timetable"][0]["day"] == "Monday"
    assert [exam["name"] for exam in data["exams"]] == ["Released"]
    assert client_for(bob).get(url).status_code == 404
    exam = Exam.objects.get(name="Released")
    card_url = reverse("v1:core:personal-report-card", kwargs={"pk": enrolment.learner_id, "exam_id": exam.id})
    card = client_for(alice).get(card_url)
    assert card.status_code == 200 and card.data["learner"] == "Alice Example"
    assert card.data["subjects"][0]["marks_obtained"] == "70.00"
    assert client_for(bob).get(card_url).status_code == 404
    unpublished = Exam.objects.get(name="Unreleased")
    assert client_for(alice).get(reverse("v1:core:personal-report-card", kwargs={"pk": enrolment.learner_id, "exam_id": unpublished.id})).status_code == 404
    parent.is_active = False
    parent.save(update_fields=["is_active"])
    assert client_for(parent_user).get(url).status_code == 404
    assert client_for(parent_user).get(card_url).status_code == 404


def test_statement_is_limited_to_guardian_linked_child(school_data):
    from apps.billing.models import Invoice
    alice, bob, parent_user, _ = school_data
    enrolment = Enrolment.objects.get(learner__user=alice)
    term = AcademicTerm.objects.create(year=enrolment.academic_year, name="Term 1", sequence=1,
                                       start_date=date(2026, 1, 1), end_date=date(2026, 4, 1))
    Invoice.objects.create(number="INV-A", enrolment=enrolment, academic_year=enrolment.academic_year, term=term,
                           issued_on=date(2026, 1, 2), subtotal=Decimal("123.4567"), total=Decimal("123.4567"), discount_total=Decimal("0"))
    url = reverse("v1:core:personal-statement", kwargs={"pk": enrolment.learner_id})
    response = client_for(parent_user).get(url)
    assert response.status_code == 200
    assert response.data["total_billed"] == "123.4567"
    assert response.data["balance"] == "123.4567"
    assert response.data["invoices"][0]["number"] == "INV-A"
    assert client_for(alice).get(url).status_code == 404
    assert client_for(bob).get(url).status_code == 404
    other_id = Learner.objects.get(user=bob).pk
    assert client_for(parent_user).get(reverse("v1:core:personal-statement", kwargs={"pk": other_id})).status_code == 404


def test_personal_history_is_paginated_and_scoped_by_learner_and_class(school_data):
    alice, bob, parent_user, _ = school_data
    enrolment = Enrolment.objects.get(learner__user=alice)
    url = reverse("v1:core:personal-history", kwargs={"pk": enrolment.learner_id})
    result = client_for(parent_user).get(url, {"kind": "homework", "page_size": 1})
    assert result.status_code == 200 and result.data["count"] == 1
    assert result.data["results"][0]["title"] == "Practice"
    attendance = client_for(alice).get(url, {"kind": "attendance"})
    assert attendance.data["results"][0]["status"] == "Present"
    assert client_for(bob).get(url, {"kind": "homework"}).status_code == 404
    assert client_for(parent_user).get(url, {"kind": "unknown"}).status_code == 400


def test_homework_history_matches_the_enrolment_year_and_class(school_data, settings, tmp_path):
    from apps.homework.models import HomeworkSubmission

    settings.MEDIA_ROOT = tmp_path
    alice, bob, _, _ = school_data
    current = Enrolment.objects.get(learner__user=alice)
    old_year = AcademicYear.objects.create(name="Previous", start_date=date(2025, 1, 1), end_date=date(2025, 12, 31))
    old_class = ClassSection.objects.create(class_level=current.class_section.class_level, section=Section.objects.create(name="Old"))
    old_enrolment = Enrolment.objects.create(learner=current.learner, academic_year=old_year, class_section=old_class, is_active=False)
    subject = Subject.objects.get(code="MATH")
    previous = Homework.objects.create(academic_year=old_year, class_section=old_class, subject=subject,
        title="Previous class", assigned_on=date(2025, 1, 1), due_on=date(2025, 1, 2))
    previous.attachment.save("previous.txt", SimpleUploadedFile("previous.txt", b"history"))
    prior_submission = HomeworkSubmission.objects.create(homework=previous, enrolment=old_enrolment, answer="Earlier answer")
    Homework.objects.create(academic_year=old_year, class_section=current.class_section, subject=subject,
        title="Wrong year and class", assigned_on=date(2025, 1, 1), due_on=date(2025, 1, 2))
    url = reverse("v1:core:personal-history", kwargs={"pk": current.learner_id})
    history = client_for(alice).get(url, {"kind": "homework"}).data["results"]
    titles = {row["title"] for row in history}
    assert titles == {"Practice", "Previous class"}
    earlier = next(row for row in history if row["id"] == previous.id)
    assert earlier["own_submission"]["id"] == prior_submission.id
    assert earlier["own_submission"]["answer"] == "Earlier answer"
    assert not earlier["can_submit"]
    attachment_url = reverse("v1:core:personal-homework-attachment", kwargs={"pk": previous.pk})
    response = client_for(alice).get(attachment_url)
    assert response.status_code == 200 and b"".join(response.streaming_content) == b"history"
    assert client_for(bob).get(attachment_url).status_code == 404


def test_historical_report_cards_are_limited_to_linked_learner_and_released_exam(school_data):
    alice, bob, parent_user, _ = school_data
    current = Enrolment.objects.get(learner__user=alice)
    old_year = AcademicYear.objects.create(name="Previous", start_date=date(2025, 1, 1), end_date=date(2025, 12, 31))
    old_class = ClassSection.objects.create(class_level=current.class_section.class_level, section=Section.objects.create(name="Old"))
    old = Enrolment.objects.create(learner=current.learner, academic_year=old_year, class_section=old_class, is_active=False)
    exam = Exam.objects.create(academic_year=old_year, name="Last year", is_published=True)
    paper = ExamPaper.objects.create(exam=exam, class_section=old_class, subject=Subject.objects.get(code="MATH"))
    ExamResult.objects.create(paper=paper, enrolment=old, marks_obtained=65)
    details_url = reverse("v1:core:personal-learner", kwargs={"pk": current.learner_id})
    assert any(e["name"] == "Last year" and e["year"] == "Previous" for e in client_for(parent_user).get(details_url).data["exams"])
    card_url = reverse("v1:core:personal-report-card", kwargs={"pk": current.learner_id, "exam_id": exam.pk})
    response = client_for(parent_user).get(card_url)
    assert response.status_code == 200 and response.data["subjects"][0]["marks_obtained"] == "65.00"
    assert client_for(bob).get(card_url).status_code == 404
    exam.is_published = False
    exam.save(update_fields=["is_published"])
    assert client_for(alice).get(card_url).status_code == 404


def test_homework_submission_and_teacher_review_are_scoped(school_data):
    from apps.accounts.models import Role
    alice, bob, parent, _ = school_data
    homework = Homework.objects.get(title="Practice")
    submit_url = reverse("v1:homework:submit", kwargs={"pk": homework.pk})
    assert client_for(parent).post(submit_url, {"answer": "Not allowed"}, format="json").status_code == 404
    assert client_for(alice).post(submit_url, {"answer": ""}, format="json").status_code == 400
    upload = SimpleUploadedFile("answer.txt", b"student work", content_type="text/plain")
    result = client_for(alice).post(submit_url, {"answer": "My answer", "attachment": upload}, format="multipart")
    assert result.status_code == 201 and result.data["has_attachment"]
    portal_url = reverse("v1:core:personal-portal")
    alice_row = client_for(alice).get(portal_url).data["learners"][0]["homework"][0]
    assert alice_row["own_submission"]["id"] == result.data["id"]
    assert alice_row["own_submission"]["answer"] == "My answer"
    assert alice_row["own_submission"]["has_attachment"] is True
    guardian_row = client_for(parent).get(portal_url).data["learners"][0]["homework"][0]
    assert guardian_row["submitted"] and guardian_row["own_submission"] is None
    other_row = client_for(bob).get(portal_url).data["learners"][0]["homework"][0]
    assert not other_row["submitted"] and other_row["own_submission"] is None
    history_url = reverse("v1:core:personal-history", kwargs={"pk": alice.learner_profile.pk})
    own_history = client_for(alice).get(history_url, {"kind": "homework"}).data["results"][0]
    assert own_history["own_submission"]["id"] == result.data["id"]
    assert client_for(parent).get(history_url, {"kind": "homework"}).data["results"][0]["own_submission"] is None
    assert client_for(bob).get(history_url, {"kind": "homework"}).status_code == 404
    duplicate = client_for(alice).post(submit_url, {"answer": "again"}, format="json")
    assert duplicate.status_code == 409
    assert duplicate.data["error"]["code"] == "already_submitted"
    assert duplicate.data["error"]["message"] == "Work has already been submitted."
    file_url = reverse("v1:homework:submission-file", kwargs={"pk": result.data["id"]})
    assert client_for(bob).get(file_url).status_code == 404
    assert client_for(parent).get(file_url).status_code == 404
    own = client_for(alice).get(file_url)
    assert own.status_code == 200 and b"".join(own.streaming_content) == b"student work"
    teacher = User.objects.create_user(username="review_teacher", password="password", user_type="staff")
    teacher.roles.add(Role.objects.get(code="teacher"))
    review_url = reverse("v1:homework:submissions", kwargs={"pk": homework.pk})
    assert client_for(teacher).get(review_url).status_code == 404
    SubjectAllocation.objects.create(academic_year=homework.academic_year, class_section=homework.class_section, subject=homework.subject, teacher=teacher)
    response = client_for(teacher).get(review_url)
    assert response.status_code == 200 and response.data["results"][0]["answer"] == "My answer"
    reviewed = client_for(teacher).get(file_url)
    assert reviewed.status_code == 200 and b"".join(reviewed.streaming_content) == b"student work"


def test_personal_history_invalid_kind_has_consistent_error(school_data):
    learner, _, _, _ = school_data
    url = reverse("v1:core:personal-history", kwargs={"pk": learner.learner_profile.pk})
    response = client_for(learner).get(url, {"kind": "invalid"})
    assert response.status_code == 400
    assert response.data["error"]["code"] == "invalid_history_kind"
    assert response.data["error"]["message"] == "Choose homework or attendance."


def test_homework_submission_rejects_invalid_files_and_wrong_class(school_data):
    alice, _, _, _ = school_data
    homework = Homework.objects.get(title="Practice")
    url = reverse("v1:homework:submit", kwargs={"pk": homework.pk})
    assert client_for(alice).post(url, {"attachment": SimpleUploadedFile("bad.exe", b"bad")}, format="multipart").status_code == 400
    other = ClassSection.objects.create(class_level=homework.class_section.class_level, section=Section.objects.create(name="Other"))
    homework.class_section = other
    homework.save(update_fields=["class_section"])
    assert client_for(alice).post(url, {"answer": "not mine"}, format="json").status_code == 404


def test_homework_unrelated_integrity_error_is_not_reported_as_duplicate(school_data, monkeypatch):
    from django.db import IntegrityError
    from apps.homework.models import HomeworkSubmission

    alice, _, _, _ = school_data
    homework = Homework.objects.get(title="Practice")
    def fail_create(*args, **kwargs):
        raise IntegrityError("synthetic unrelated database failure")
    monkeypatch.setattr(HomeworkSubmission.objects, "create", fail_create)
    url = reverse("v1:homework:submit", kwargs={"pk": homework.pk})
    response = client_for(alice).post(url, {"answer": "test"}, format="json")
    assert response.status_code == 500
    assert "synthetic unrelated" not in str(response.data)


def test_failed_homework_file_save_removes_new_file_and_rolls_back(school_data, settings, monkeypatch):
    from apps.homework.models import HomeworkSubmission

    alice, _, _, _ = school_data
    homework = Homework.objects.get(title="Practice")
    original_save = HomeworkSubmission.save
    def fail_after_upload(instance, *args, **kwargs):
        if instance.pk and instance.attachment:
            raise RuntimeError("synthetic database failure after upload")
        return original_save(instance, *args, **kwargs)
    monkeypatch.setattr(HomeworkSubmission, "save", fail_after_upload)
    url = reverse("v1:homework:submit", kwargs={"pk": homework.pk})
    upload = SimpleUploadedFile("answer.txt", b"synthetic private work", content_type="text/plain")
    response = client_for(alice).post(url, {"attachment": upload}, format="multipart")
    assert response.status_code == 500
    assert "synthetic database failure" not in str(response.data)
    assert not HomeworkSubmission.objects.filter(homework=homework).exists()
    assert not any(path.is_file() for path in settings.PRIVATE_HOMEWORK_ROOT.rglob("*"))


def test_homework_cleanup_failure_is_logged_without_private_filename(school_data, settings, monkeypatch, caplog):
    from apps.homework.models import HomeworkSubmission
    from apps.homework.storage import PrivateHomeworkStorage

    alice, _, _, _ = school_data
    homework = Homework.objects.get(title="Practice")
    original_save = HomeworkSubmission.save
    def fail_after_upload(instance, *args, **kwargs):
        if instance.pk and instance.attachment:
            raise RuntimeError("synthetic save failure")
        return original_save(instance, *args, **kwargs)
    def fail_delete(*args, **kwargs):
        raise OSError("synthetic private filename")
    monkeypatch.setattr(HomeworkSubmission, "save", fail_after_upload)
    monkeypatch.setattr(PrivateHomeworkStorage, "delete", fail_delete)
    url = reverse("v1:homework:submit", kwargs={"pk": homework.pk})
    upload = SimpleUploadedFile("private-name.txt", b"synthetic", content_type="text/plain")
    response = client_for(alice).post(url, {"attachment": upload}, format="multipart")
    assert response.status_code == 500
    assert not HomeworkSubmission.objects.filter(homework=homework).exists()
    assert any(path.is_file() for path in settings.PRIVATE_HOMEWORK_ROOT.rglob("*"))
    warnings = [record.getMessage() for record in caplog.records if record.name == "apps.homework.submission_views"]
    assert warnings == ["Unable to clean up a failed homework upload"]


def test_uncertain_homework_commit_keeps_file_for_review(school_data, settings, monkeypatch, caplog):
    from contextlib import contextmanager
    from types import SimpleNamespace
    from django.db import transaction
    from apps.homework import submission_views
    from apps.homework.models import HomeworkSubmission

    original_atomic = transaction.atomic
    @contextmanager
    def uncertain_commit():
        with original_atomic():
            yield
        raise RuntimeError("synthetic uncertain commit outcome")

    monkeypatch.setattr(submission_views, "transaction", SimpleNamespace(atomic=uncertain_commit))
    alice, _, _, _ = school_data
    homework = Homework.objects.get(title="Practice")
    url = reverse("v1:homework:submit", kwargs={"pk": homework.pk})
    upload = SimpleUploadedFile("answer.txt", b"synthetic", content_type="text/plain")
    response = client_for(alice).post(url, {"attachment": upload}, format="multipart")
    assert response.status_code == 500
    submission = HomeworkSubmission.objects.get(homework=homework)
    assert submission.attachment.storage.exists(submission.attachment.name)
    assert any(path.is_file() for path in settings.PRIVATE_HOMEWORK_ROOT.rglob("*"))
    assert any("commit outcome is uncertain" in record.getMessage() for record in caplog.records)


@pytest.mark.django_db(transaction=True)
def test_concurrent_homework_uploads_leave_only_the_winning_file(school_data, settings, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier, local
    from django.db import connections
    from django.db.models.query import QuerySet
    from apps.homework.models import HomeworkSubmission

    alice, _, _, _ = school_data
    homework = Homework.objects.get(title="Practice")
    url = reverse("v1:homework:submit", kwargs={"pk": homework.pk})
    barrier = Barrier(2, timeout=10)
    thread_state = local()
    original_exists = QuerySet.exists

    def synchronised_exists(queryset):
        result = original_exists(queryset)
        if queryset.model is HomeworkSubmission and not getattr(thread_state, "checked", False):
            thread_state.checked = True
            barrier.wait()
        return result

    monkeypatch.setattr(QuerySet, "exists", synchronised_exists)

    def submit(index):
        try:
            upload = SimpleUploadedFile(f"answer{index}.txt", f"work {index}".encode(), content_type="text/plain")
            return client_for(alice).post(url, {"attachment": upload}, format="multipart").status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(submit, (1, 2)))
    assert sorted(results) == [201, 409]
    submissions = list(HomeworkSubmission.objects.filter(homework=homework))
    assert len(submissions) == 1
    files = [path for path in settings.PRIVATE_HOMEWORK_ROOT.rglob("*") if path.is_file()]
    assert len(files) == 1
    assert files[0].read_bytes() in (b"work 1", b"work 2")
    assert submissions[0].attachment.name.endswith(files[0].name)


def test_current_academic_context_is_available_to_signed_in_teacher(school_data):
    teacher = User.objects.create_user(username="context_teacher", password="password", user_type="staff")
    url = reverse("v1:schoolsettings:current-context")
    assert APIClient().get(url).status_code in (401, 403)
    response = client_for(teacher).get(url)
    assert response.status_code == 200 and response.data["academic_year"]["name"] == "Current"
