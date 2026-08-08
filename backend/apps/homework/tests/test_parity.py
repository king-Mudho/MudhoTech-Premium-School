"""
Functional parity — Protocol Step 7.

Measured against the recorded decision per rule (docs/TRACEABILITY.md).

  PRESERVE  — new behaviour must match legacy
  IMPROVE   — legacy was wrong or absent
  DEPRECATE — legacy behaviour deliberately not carried forward

Legacy sources re-read during Step 1:
  mks/application/controllers/Homework.php
  mks/application/models/Homework_model.php
  mks/  DB: homework · homework_evaluation
"""

from datetime import date, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db.utils import IntegrityError

from apps.homework.models import EvaluationStatus, Homework, HomeworkEvaluation
from apps.homework.services import homework_service


# =============================================================== PRESERVE


@pytest.mark.django_db
def test_parity_homework_is_set_for_a_class_and_subject(homework, grade4, maths):
    """
    PRESERVE. Legacy `homework` carried class_id, section_id and subject_id —
    work is set for one class-section in one subject. Same shape.
    """
    assert homework.class_section == grade4
    assert homework.subject == maths


@pytest.mark.django_db
def test_parity_teacher_records_completion_per_learner(homework, enrolments):
    """
    PRESERVE. Legacy `homework_evaluation` was the teacher marking each learner
    Complete/Incomplete. There is NO learner-side submission anywhere in
    Homework.php, so none is invented here — that would be new functionality,
    not parity.
    """
    homework_service.record_evaluations(
        homework=homework,
        entries=[{"enrolment": enrolments[0].pk, "status": "complete"}],
    )
    assert HomeworkEvaluation.objects.get().status == "complete"


@pytest.mark.django_db
def test_parity_evaluation_sheet_lists_all_learners(homework, enrolments):
    """
    PRESERVE. Legacy listed every learner in the class so the teacher could mark
    them, whether or not a row already existed.
    """
    HomeworkEvaluation.objects.create(
        homework=homework, enrolment=enrolments[0], status="complete"
    )
    rows = homework_service.evaluation_sheet(homework)
    assert len(rows) == 3


@pytest.mark.django_db
def test_parity_inactive_learners_excluded(homework, enrolments, learners):
    """PRESERVE. Legacy filtered `students.is_active = 'yes'`."""
    from apps.learners.services import admission_service

    admission_service.set_learner_active(learner=learners[0], is_active=False)
    assert len(homework_service.evaluation_sheet(homework)) == 2


@pytest.mark.django_db
def test_parity_homework_report_exists(homework, enrolments, year):
    """PRESERVE. Legacy had a homework report screen (`homework_report` permission)."""
    rows = homework_service.homework_report(academic_year=year)
    assert rows and rows[0]["title"] == homework.title


@pytest.mark.django_db
def test_parity_attachment_supported(homework):
    """PRESERVE. Legacy `homework.document` held a single uploaded file."""
    assert hasattr(homework, "attachment")


# ================================================================ IMPROVE


@pytest.mark.django_db
def test_parity_homework_is_year_scoped(
    homework, enrolments, last_year, grade4
):
    """
    IMPROVE — BR-HW-001. ★ The defect this module's design turns on.

    Legacy `homework` had NO session column, and `Homework_model` joined
    `student_session` on class_id + section_id with no session filter. A learner
    who was in Grade 4 A in any previous year therefore appeared on this year's
    evaluation list. `group_by(student_id)` hid the duplicate rows rather than
    fixing the cause.
    """
    from apps.learners.models import Enrolment, Learner

    past = Learner.objects.create(
        admission_no="ADM-PAST", first_name="Past", last_name="Pupil", gender="male"
    )
    Enrolment.objects.create(
        learner=past, academic_year=last_year, class_section=grade4
    )

    rows = homework_service.evaluation_sheet(homework)
    assert len(rows) == 3
    assert all(
        row["enrolment"].academic_year_id == homework.academic_year_id for row in rows
    )


@pytest.mark.django_db
def test_parity_one_evaluation_per_learner(homework, enrolments):
    """
    IMPROVE — BR-HW-003. Legacy `homework_evaluation` had no unique constraint,
    so re-evaluating inserted a second row and the report counted both.
    """
    HomeworkEvaluation.objects.create(
        homework=homework, enrolment=enrolments[0], status="complete"
    )
    with pytest.raises(IntegrityError):
        HomeworkEvaluation.objects.create(
            homework=homework, enrolment=enrolments[0], status="incomplete"
        )


@pytest.mark.django_db
def test_parity_status_is_constrained(homework, enrolments):
    """
    IMPROVE — BR-HW-004. Legacy `status` was varchar(100) free text; only
    'Complete' and 'Incomplete' were ever written, with nothing enforcing it.
    """
    assert "complete" in EvaluationStatus.values
    evaluation = HomeworkEvaluation(
        homework=homework, enrolment=enrolments[0], status="whatever"
    )
    with pytest.raises(ValidationError):
        evaluation.full_clean()


@pytest.mark.django_db
def test_parity_dates_are_validated(year, grade4, maths, allocation):
    """
    IMPROVE — BR-HW-002. Legacy validated neither date; `submit_date` was
    `date NOT NULL` with no default, so zero-dates were routine.
    """
    with pytest.raises(ValidationError):
        homework_service.assign_homework(
            academic_year=year,
            class_section=grade4,
            subject=maths,
            title="Backwards",
            assigned_on=date.today(),
            due_on=date.today() - timedelta(days=2),
        )


@pytest.mark.django_db
def test_parity_subject_must_be_taught_to_the_class(year, grade4, shona):
    """
    IMPROVE — BR-HW-006. Legacy's form listed every subject, so homework could
    be set for a subject the class is not taught at all.
    """
    with pytest.raises(homework_service.HomeworkError):
        homework_service.assign_homework(
            academic_year=year,
            class_section=grade4,
            subject=shona,
            title="Not taught",
            due_on=date.today() + timedelta(days=2),
        )


@pytest.mark.django_db
def test_parity_cross_class_evaluation_rejected(homework, year, enrolments):
    """
    IMPROVE — BR-HW-005. Legacy looped whatever student ids the form posted.
    """
    from apps.academics.models import ClassLevel, ClassSection, Section
    from apps.learners.models import Enrolment, Learner

    other_section = ClassSection.objects.create(
        class_level=ClassLevel.objects.create(name="Grade 6", sequence=6),
        section=Section.objects.get_or_create(name="C")[0],
    )
    outsider = Learner.objects.create(
        admission_no="ADM-X", first_name="Out", last_name="Sider", gender="male"
    )
    other = Enrolment.objects.create(
        learner=outsider, academic_year=year, class_section=other_section
    )

    with pytest.raises(homework_service.HomeworkError):
        homework_service.record_evaluations(
            homework=homework, entries=[{"enrolment": other.pk, "status": "complete"}]
        )


@pytest.mark.django_db
def test_parity_description_is_not_length_capped(year, grade4, maths, allocation):
    """
    IMPROVE. Legacy `description` was varchar(500) — too short for real
    instructions, and silently truncated in MySQL's non-strict mode.
    """
    long_text = "x" * 3000
    homework = homework_service.assign_homework(
        academic_year=year,
        class_section=grade4,
        subject=maths,
        title="Long brief",
        description=long_text,
        due_on=date.today() + timedelta(days=1),
    )
    homework.refresh_from_db()
    assert len(homework.description) == 3000


# =============================================================== DEPRECATE


@pytest.mark.django_db
def test_parity_audit_columns_are_real_foreign_keys(homework, teacher):
    """
    DEPRECATE. Legacy `homework.created_by` and `evaluated_by` were bare ints
    with no foreign key — audit columns with no integrity behind them.
    """
    assert homework.assigned_by == teacher
    field = Homework._meta.get_field("assigned_by")
    assert field.is_relation


@pytest.mark.django_db
def test_parity_evaluation_attaches_to_enrolment_not_learner(homework, enrolments):
    """
    DEPRECATE. Legacy `homework_evaluation.student_id` pointed at the learner
    directly, losing which year and class the work was set in. Attached to the
    enrolment here, matching Attendance.
    """
    evaluation = HomeworkEvaluation.objects.create(
        homework=homework, enrolment=enrolments[0], status="complete"
    )
    assert evaluation.enrolment.academic_year_id == homework.academic_year_id
