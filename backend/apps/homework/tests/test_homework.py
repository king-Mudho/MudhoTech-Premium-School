"""Homework rules — BR-HW-001..006."""

from datetime import date, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db.utils import IntegrityError

from apps.homework.models import Homework, HomeworkEvaluation
from apps.homework.services import homework_service


# ---------------------------------------------------------------- BR-HW-001


@pytest.mark.django_db
def test_homework_belongs_to_an_academic_year(homework, year):
    """
    BR-HW-001 (Improve). Legacy `homework` had class_id and section_id but NO
    session column at all.
    """
    assert homework.academic_year == year


@pytest.mark.django_db
def test_evaluation_sheet_only_lists_this_years_learners(
    homework, enrolments, last_year, grade4, learners
):
    """
    BR-HW-001 (Improve) — the defect this rule exists for.

    Legacy `Homework_model` joined `student_session` on class_id + section_id
    with no session filter, so a learner who was in Grade 4 A in a previous year
    still appeared on this year's evaluation list. The `group_by(student_id)`
    hid the duplicate rows without fixing the cause.
    """
    from apps.learners.models import Enrolment, Learner

    old_learner = Learner.objects.create(
        admission_no="ADM-OLD", first_name="Past", last_name="Pupil", gender="male"
    )
    Enrolment.objects.create(
        learner=old_learner, academic_year=last_year, class_section=grade4
    )

    rows = homework_service.evaluation_sheet(homework)
    names = {row["enrolment"].learner.admission_no for row in rows}

    assert len(rows) == 3
    assert "ADM-OLD" not in names


# ---------------------------------------------------------------- BR-HW-002


@pytest.mark.django_db
def test_due_date_cannot_precede_assigned_date(year, grade4, maths, allocation):
    """
    BR-HW-002 (Improve). Legacy validated neither date, and `submit_date` was
    `date NOT NULL` with no default — so zero-dates were routine.
    """
    with pytest.raises(ValidationError):
        homework_service.assign_homework(
            academic_year=year,
            class_section=grade4,
            subject=maths,
            title="Backwards",
            assigned_on=date.today(),
            due_on=date.today() - timedelta(days=1),
        )


@pytest.mark.django_db
def test_due_date_constraint_is_enforced_by_the_database(year, grade4, maths):
    with pytest.raises(IntegrityError):
        Homework.objects.create(
            academic_year=year,
            class_section=grade4,
            subject=maths,
            title="Bad",
            assigned_on=date.today(),
            due_on=date.today() - timedelta(days=5),
        )


@pytest.mark.django_db
def test_same_day_due_date_is_allowed(year, grade4, maths, allocation):
    homework = homework_service.assign_homework(
        academic_year=year,
        class_section=grade4,
        subject=maths,
        title="Due today",
        assigned_on=date.today(),
        due_on=date.today(),
    )
    assert homework.due_on == homework.assigned_on


# ---------------------------------------------------------------- BR-HW-006


@pytest.mark.django_db
def test_subject_must_be_allocated_to_the_class(year, grade4, shona):
    """
    BR-HW-006 (Improve). Legacy listed every subject in the form, so homework
    could be set for a subject the class is not taught.
    """
    with pytest.raises(homework_service.HomeworkError) as exc:
        homework_service.assign_homework(
            academic_year=year,
            class_section=grade4,
            subject=shona,
            title="Not taught here",
            due_on=date.today() + timedelta(days=2),
        )
    assert exc.value.code == "subject_not_allocated"


@pytest.mark.django_db
def test_allocation_is_checked_per_year(year, last_year, grade4, maths, allocation):
    """An allocation for this year does not authorise homework in another."""
    with pytest.raises(homework_service.HomeworkError):
        homework_service.assign_homework(
            academic_year=last_year,
            class_section=grade4,
            subject=maths,
            title="Wrong year",
            due_on=date.today() + timedelta(days=2),
        )


# ------------------------------------------------------------ BR-HW-003/004/005


@pytest.mark.django_db
def test_one_evaluation_per_learner_per_homework(homework, enrolments):
    """
    BR-HW-003 (Improve). Legacy had no unique constraint, so re-evaluating a
    learner inserted a second row and the report counted both.
    """
    HomeworkEvaluation.objects.create(
        homework=homework, enrolment=enrolments[0], status="complete"
    )
    with pytest.raises(IntegrityError):
        HomeworkEvaluation.objects.create(
            homework=homework, enrolment=enrolments[0], status="incomplete"
        )


@pytest.mark.django_db
def test_re_evaluating_corrects_rather_than_duplicating(homework, enrolments):
    entries = [{"enrolment": enrolments[0].pk, "status": "complete"}]
    first = homework_service.record_evaluations(homework=homework, entries=entries)
    second = homework_service.record_evaluations(
        homework=homework,
        entries=[{"enrolment": enrolments[0].pk, "status": "incomplete"}],
    )

    assert first["created"] == 1
    assert second["updated"] == 1
    assert HomeworkEvaluation.objects.count() == 1
    assert HomeworkEvaluation.objects.get().status == "incomplete"


@pytest.mark.django_db
def test_evaluation_status_is_constrained(homework, enrolments):
    """
    BR-HW-004 (Improve). Legacy `status` was varchar(100) free text — only
    'Complete'/'Incomplete' were ever written, with nothing enforcing it.
    """
    from apps.homework.models import EvaluationStatus

    assert set(EvaluationStatus.values) == {
        "complete",
        "incomplete",
        "not_submitted",
        "excused",
    }


@pytest.mark.django_db
def test_cannot_evaluate_a_learner_from_another_class(
    homework, enrolments, year, last_year, grade4
):
    """BR-HW-005."""
    from apps.academics.models import ClassLevel, ClassSection, Section
    from apps.learners.models import Enrolment, Learner

    other_section = ClassSection.objects.create(
        class_level=ClassLevel.objects.create(name="Grade 5", sequence=5),
        section=Section.objects.get_or_create(name="B")[0],
    )
    outsider = Learner.objects.create(
        admission_no="ADM-OUT", first_name="Out", last_name="Sider", gender="male"
    )
    other = Enrolment.objects.create(
        learner=outsider, academic_year=year, class_section=other_section
    )

    with pytest.raises(homework_service.HomeworkError) as exc:
        homework_service.record_evaluations(
            homework=homework, entries=[{"enrolment": other.pk, "status": "complete"}]
        )
    assert exc.value.code == "learner_not_in_class"


@pytest.mark.django_db
def test_bulk_evaluation(homework, enrolments):
    result = homework_service.record_evaluations(
        homework=homework,
        entries=[
            {"enrolment": enrolments[0].pk, "status": "complete"},
            {"enrolment": enrolments[1].pk, "status": "incomplete", "remark": "Partial"},
            {"enrolment": enrolments[2].pk, "status": "not_submitted"},
        ],
    )
    assert result["created"] == 3
    assert HomeworkEvaluation.objects.count() == 3


# ------------------------------------------------------------------- reporting


@pytest.mark.django_db
def test_evaluation_sheet_shows_evaluated_and_unevaluated(homework, enrolments):
    HomeworkEvaluation.objects.create(
        homework=homework, enrolment=enrolments[0], status="complete"
    )
    rows = homework_service.evaluation_sheet(homework)
    assert len(rows) == 3
    assert rows[0]["evaluation"] is not None
    assert rows[1]["evaluation"] is None


@pytest.mark.django_db
def test_evaluation_sheet_excludes_withdrawn_learners(homework, enrolments, learners):
    from apps.learners.services import admission_service

    admission_service.set_learner_active(learner=learners[0], is_active=False)
    assert len(homework_service.evaluation_sheet(homework)) == 2


@pytest.mark.django_db
def test_homework_report_completion_rate(homework, enrolments, year):
    homework_service.record_evaluations(
        homework=homework,
        entries=[
            {"enrolment": enrolments[0].pk, "status": "complete"},
            {"enrolment": enrolments[1].pk, "status": "complete"},
            {"enrolment": enrolments[2].pk, "status": "incomplete"},
        ],
    )
    rows = homework_service.homework_report(academic_year=year)
    assert len(rows) == 1
    assert rows[0]["expected"] == 3
    assert rows[0]["evaluated"] == 3
    assert rows[0]["complete"] == 2
    assert rows[0]["completion_rate"] == pytest.approx(66.67, abs=0.01)


@pytest.mark.django_db
def test_report_completion_rate_is_none_without_evaluations(homework, enrolments, year):
    rows = homework_service.homework_report(academic_year=year)
    assert rows[0]["evaluated"] == 0
    assert rows[0]["completion_rate"] is None


@pytest.mark.django_db
def test_overdue_flag(year, grade4, maths, allocation):
    overdue = Homework.objects.create(
        academic_year=year,
        class_section=grade4,
        subject=maths,
        title="Late",
        assigned_on=date.today() - timedelta(days=10),
        due_on=date.today() - timedelta(days=3),
    )
    assert overdue.is_overdue is True
