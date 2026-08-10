"""
Functional parity — Protocol Step 7.

Measured against the recorded decision per rule (docs/TRACEABILITY.md).

  PRESERVE  — new behaviour must match legacy
  IMPROVE   — legacy was wrong or absent
  DEPRECATE — legacy behaviour deliberately not carried forward

Legacy sources re-read during Step 1:
  mks/application/controllers/admin/Mark.php · Exam.php · Examschedule.php
  mks/application/controllers/admin/Endofterm.php
  mks/  DB: exams · exam_schedules · exam_results · grades
"""

import json
from decimal import Decimal

import pytest
from django.db.utils import IntegrityError
from django.urls import reverse

from apps.examinations.models import ExamPaper, ExamResult
from apps.examinations.services import marks_service


# =============================================================== PRESERVE


@pytest.mark.django_db
def test_parity_exam_has_papers_per_class_and_subject(paper, grade4, maths):
    """
    PRESERVE. Legacy `exam_schedules` held one row per subject sitting, with
    full_marks and passing_marks. Same shape.
    """
    assert paper.class_section == grade4
    assert paper.subject == maths
    assert paper.full_marks == Decimal("100.00")
    assert paper.pass_marks == Decimal("40.00")


@pytest.mark.django_db
def test_parity_marks_sheet_lists_the_whole_class(paper, enrolments):
    """
    PRESERVE. Legacy `admin/Mark.php` rendered every learner in the class so the
    teacher could enter marks in one pass.
    """
    assert len(marks_service.marks_sheet(paper)) == 3


@pytest.mark.django_db
def test_parity_grades_come_from_a_band_table(scale):
    """
    PRESERVE (intent). Legacy `grades` mapped a mark range to a letter, looked up
    by `Endofterm::get_grade_from_db()`. Same concept, now with overlap forbidden.
    """
    assert marks_service.grade_for(Decimal("85"), scale).name == "A"


@pytest.mark.django_db
def test_parity_report_card_totals_and_grade(exam, paper, enrolments, scale):
    """
    PRESERVE. Legacy's end-of-term report produced per-subject marks plus a total
    and an overall comment band. Same output, correct arithmetic.
    """
    marks_service.record_marks(
        paper=paper, entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "72"}]
    )
    exam.is_published = True
    exam.save(update_fields=["is_published"])

    card = marks_service.report_card(enrolment=enrolments[0], exam=exam)
    assert card["total_obtained"] == Decimal("72.00")
    assert card["overall_grade"] == "B"


# ================================================================ IMPROVE


@pytest.mark.django_db
def test_parity_marks_are_bounded_by_the_full_mark(paper, enrolments):
    """
    IMPROVE — BR-EXM-003. ★

    Legacy `admin/Mark.php:207` did
      `$record['get_marks'] = $this->input->post('student_number'.$student.'_'.$exam);`
    and wrote it straight to the database. There was NO upper bound anywhere, so
    150 out of 100 was accepted and every percentage derived from it was wrong.
    """
    with pytest.raises(marks_service.ExaminationError):
        marks_service.record_marks(
            paper=paper,
            entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "150"}],
        )


@pytest.mark.django_db
def test_parity_absence_is_not_a_zero(paper, enrolments):
    """
    IMPROVE — BR-EXM-006. ★

    Legacy initialised `$record['get_marks'] = 0;` and only overwrote it if a
    value was posted, so a learner who missed the paper was stored identically to
    one who sat it and scored nothing — and both dragged the average down equally.
    """
    marks_service.record_marks(
        paper=paper, entries=[{"enrolment": enrolments[0].pk, "was_present": False}]
    )
    result = ExamResult.objects.get()
    assert result.marks_obtained is None
    assert result.was_present is False


@pytest.mark.django_db
def test_parity_percentage_uses_the_papers_real_full_mark(
    paper_out_of_50, enrolments
):
    """
    IMPROVE — BR-EXM-007. ★

    Legacy `Endofterm.php:174` computed
      `$percentage = ($mark / 100) * 100;   // since full mark is 100`
    — a no-op that hardcoded 100, while `exam_schedules.full_marks` was a real
    column that could hold anything. Any paper not out of 100 got a wrong
    percentage and therefore a wrong comment band.
    """
    marks_service.record_marks(
        paper=paper_out_of_50,
        entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "30"}],
    )
    # 30/50 is 60%, not 30%.
    assert ExamResult.objects.get().percentage == Decimal("60")


@pytest.mark.django_db
def test_parity_absent_papers_excluded_from_the_aggregate(
    exam, paper, paper_out_of_50, enrolments, scale
):
    """
    IMPROVE. A consequence of BR-EXM-006: because legacy stored absence as zero,
    an absent paper silently depressed the learner's average. Here it is excluded.
    """
    marks_service.record_marks(
        paper=paper, entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "80"}]
    )
    marks_service.record_marks(
        paper=paper_out_of_50,
        entries=[{"enrolment": enrolments[0].pk, "was_present": False}],
    )
    exam.is_published = True
    exam.save(update_fields=["is_published"])

    card = marks_service.report_card(enrolment=enrolments[0], exam=exam)
    assert card["overall_percentage"] == Decimal("80.00")


@pytest.mark.django_db
def test_parity_one_result_per_learner_per_paper(paper, enrolments):
    """
    IMPROVE — BR-EXM-002. Legacy `exam_results` had no unique constraint on
    (exam_schedule_id, student_id), so a learner could hold two marks for one
    paper and the totals counted both.
    """
    ExamResult.objects.create(
        paper=paper, enrolment=enrolments[0], marks_obtained=Decimal("50")
    )
    with pytest.raises(IntegrityError):
        ExamResult.objects.create(
            paper=paper, enrolment=enrolments[0], marks_obtained=Decimal("60")
        )


@pytest.mark.django_db
def test_parity_pass_mark_bounded(exam, grade4, maths):
    """
    IMPROVE — BR-EXM-004. Legacy let `passing_marks` exceed `full_marks`, making
    the paper unpassable.
    """
    with pytest.raises(IntegrityError):
        ExamPaper.objects.create(
            exam=exam,
            class_section=grade4,
            subject=maths,
            full_marks=Decimal("40"),
            pass_marks=Decimal("50"),
        )


@pytest.mark.django_db
def test_parity_exam_is_term_scoped(exam, term):
    """
    IMPROVE — BR-EXM-001. Legacy `exams` carried only `sesion_id` (misspelled),
    so exams were scoped to the year but not the term — even though the school's
    reporting and billing are both term-based.
    """
    assert exam.term == term


@pytest.mark.django_db
def test_parity_results_are_hidden_until_published(exam, paper, enrolments):
    """
    IMPROVE — BR-EXM-010. Legacy had no publication gate: a mark was visible on
    the report the moment it was typed, mid-marking.
    """
    marks_service.record_marks(
        paper=paper, entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "70"}]
    )
    with pytest.raises(marks_service.ExaminationError):
        marks_service.report_card(enrolment=enrolments[0], exam=exam)


@pytest.mark.django_db
def test_parity_grade_lookup_cannot_be_ambiguous(scale):
    """
    IMPROVE — BR-EXM-008. Legacy `get_grade_from_db()` ran
      `WHERE mark_from <= mark AND mark_upto >= mark`
    and returned `row_array()` — the first match — with no active filter and
    nothing preventing overlapping bands. GradeBand forbids overlap, so at most
    one band can ever match.
    """
    from django.core.exceptions import ValidationError

    from apps.schoolsettings.models import GradeBand

    overlapping = GradeBand(
        scale=scale, name="A+", mark_from=Decimal("75"), mark_to=Decimal("95")
    )
    with pytest.raises(ValidationError):
        overlapping.full_clean()


# =============================================================== DEPRECATE


@pytest.mark.django_db
def test_parity_marks_are_decimal_not_float(paper, enrolments):
    """
    DEPRECATE — BR-EXM-005. Legacy `exam_results.get_marks` was `float(10,2)`.
    Binary float is the wrong type for a value that is summed, averaged and
    compared against a pass mark.
    """
    marks_service.record_marks(
        paper=paper, entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "33.33"}]
    )
    assert isinstance(ExamResult.objects.get().marks_obtained, Decimal)


@pytest.mark.django_db
def test_parity_marks_cross_the_wire_as_strings(
    admin_client, exam, paper, enrolments, scale
):
    """
    DEPRECATE. DRF's JSON encoder renders a raw Decimal as a FLOAT, so a report
    payload built as a plain dict would have shipped marks as JSON floats —
    exactly what API_CONVENTIONS §8 forbids. Decimals are stringified at the view
    boundary (apps/core/serialization.py).
    """
    marks_service.record_marks(
        paper=paper, entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "72.50"}]
    )
    exam.is_published = True
    exam.save(update_fields=["is_published"])

    response = admin_client.get(
        reverse("v1:examinations:report-card"),
        {"enrolment": enrolments[0].pk, "exam": exam.pk},
    )
    payload = json.loads(response.content)

    assert isinstance(payload["overall_percentage"], str)
    assert isinstance(payload["total_obtained"], str)
    assert isinstance(payload["subjects"][0]["marks_obtained"], str)
    assert payload["subjects"][0]["marks_obtained"] == "72.50"


@pytest.mark.django_db
def test_parity_result_attaches_to_enrolment_not_learner(paper, enrolments):
    """
    DEPRECATE. Legacy `exam_results.student_id` pointed at the learner directly,
    losing which year and class the paper was sat in — the same grain problem
    fixed in Attendance and Homework.
    """
    result = ExamResult.objects.create(
        paper=paper, enrolment=enrolments[0], marks_obtained=Decimal("60")
    )
    assert result.enrolment.academic_year_id == paper.exam.academic_year_id


@pytest.mark.django_db
def test_parity_paper_times_are_real_times(paper):
    """
    DEPRECATE. Legacy `exam_schedules.start_to` / `end_from` were varchar(50) —
    and misnamed, at that.
    """
    field_names = {f.name for f in ExamPaper._meta.get_fields()}
    assert "start_time" in field_names
    assert "start_to" not in field_names
