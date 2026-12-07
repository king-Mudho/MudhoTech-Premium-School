"""
Examination rules — BR-EXM-001..010.

This is the module the Blueprint flagged as "trace calculations carefully", so
the arithmetic is asserted explicitly rather than by shape.
"""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db.utils import IntegrityError

from apps.examinations.models import Exam, ExamPaper, ExamResult
from apps.examinations.services import marks_service
from apps.schoolsettings.models import GradeBand, GradeScale


# ---------------------------------------------------------------- BR-EXM-003


@pytest.mark.django_db
def test_marks_cannot_exceed_the_full_mark(paper, enrolments):
    """
    BR-EXM-003 ★ — the defect this module turns on.

    Legacy `admin/Mark.php:207` wrote whatever `get_marks` the form posted with
    NO upper bound, so 150/100 was accepted and every derived percentage was wrong.
    """
    with pytest.raises(marks_service.ExaminationError) as exc:
        marks_service.record_marks(
            paper=paper,
            entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "150"}],
        )
    assert exc.value.code == "marks_exceed_full"


@pytest.mark.django_db
def test_marks_equal_to_the_full_mark_are_allowed(paper, enrolments):
    marks_service.record_marks(
        paper=paper, entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "100"}]
    )
    assert ExamResult.objects.get().marks_obtained == Decimal("100.00")


@pytest.mark.django_db
def test_negative_marks_are_refused(paper, enrolments):
    with pytest.raises(marks_service.ExaminationError) as exc:
        marks_service.record_marks(
            paper=paper, entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "-5"}]
        )
    assert exc.value.code == "marks_negative"


@pytest.mark.django_db
def test_model_clean_also_bounds_marks(paper, enrolments):
    """Belt and braces — the model refuses it too, not just the service."""
    result = ExamResult(
        paper=paper, enrolment=enrolments[0], marks_obtained=Decimal("120")
    )
    with pytest.raises(ValidationError):
        result.clean()


# ---------------------------------------------------------------- BR-EXM-004


@pytest.mark.django_db
def test_pass_mark_cannot_exceed_full_mark(exam, grade4, maths):
    with pytest.raises(IntegrityError):
        ExamPaper.objects.create(
            exam=exam,
            class_section=grade4,
            subject=maths,
            full_marks=Decimal("50"),
            pass_marks=Decimal("60"),
        )


@pytest.mark.django_db
def test_full_marks_must_be_positive(exam, grade4, maths):
    with pytest.raises(IntegrityError):
        ExamPaper.objects.create(
            exam=exam,
            class_section=grade4,
            subject=maths,
            full_marks=Decimal("0"),
            pass_marks=Decimal("0"),
        )


# ------------------------------------------------------------ BR-EXM-002/009


@pytest.mark.django_db
def test_one_result_per_learner_per_paper(paper, enrolments):
    """BR-EXM-002: legacy had no unique constraint, so totals double-counted."""
    ExamResult.objects.create(
        paper=paper, enrolment=enrolments[0], marks_obtained=Decimal("50")
    )
    with pytest.raises(IntegrityError):
        ExamResult.objects.create(
            paper=paper, enrolment=enrolments[0], marks_obtained=Decimal("60")
        )


@pytest.mark.django_db
def test_re_entering_marks_corrects(paper, enrolments):
    first = marks_service.record_marks(
        paper=paper, entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "55"}]
    )
    second = marks_service.record_marks(
        paper=paper, entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "65"}]
    )
    assert first["created"] == 1
    assert second["updated"] == 1
    assert ExamResult.objects.count() == 1
    assert ExamResult.objects.get().marks_obtained == Decimal("65.00")


@pytest.mark.django_db
def test_cannot_mark_a_learner_from_another_class(paper, enrolments, year):
    """BR-EXM-009."""
    from apps.academics.models import ClassLevel, ClassSection, Section
    from apps.learners.models import Enrolment, Learner

    other = ClassSection.objects.create(
        class_level=ClassLevel.objects.create(name="Grade 5", sequence=5),
        section=Section.objects.get_or_create(name="B")[0],
    )
    outsider = Learner.objects.create(
        admission_no="ADM-OUT", first_name="Out", last_name="Sider", gender="male"
    )
    enrolment = Enrolment.objects.create(
        learner=outsider, academic_year=year, class_section=other
    )
    with pytest.raises(marks_service.ExaminationError) as exc:
        marks_service.record_marks(
            paper=paper, entries=[{"enrolment": enrolment.pk, "marks_obtained": "50"}]
        )
    assert exc.value.code == "learner_not_in_class"


# ---------------------------------------------------------------- BR-EXM-006


@pytest.mark.django_db
def test_absent_learner_has_no_mark_not_a_zero(paper, enrolments):
    """
    BR-EXM-006 ★. Legacy initialised `get_marks = 0` and only overwrote it if a
    value was posted, so an absent learner was indistinguishable from one who
    sat the paper and scored nothing.
    """
    marks_service.record_marks(
        paper=paper,
        entries=[{"enrolment": enrolments[0].pk, "was_present": False}],
    )
    result = ExamResult.objects.get()
    assert result.was_present is False
    assert result.marks_obtained is None


@pytest.mark.django_db
def test_marking_absent_discards_any_supplied_mark(paper, enrolments):
    marks_service.record_marks(
        paper=paper,
        entries=[
            {"enrolment": enrolments[0].pk, "was_present": False, "marks_obtained": "70"}
        ],
    )
    assert ExamResult.objects.get().marks_obtained is None


@pytest.mark.django_db
def test_database_forbids_absent_with_marks(paper, enrolments):
    with pytest.raises(IntegrityError):
        ExamResult.objects.create(
            paper=paper,
            enrolment=enrolments[0],
            was_present=False,
            marks_obtained=Decimal("40"),
        )


# ---------------------------------------------------------------- BR-EXM-007


@pytest.mark.django_db
def test_percentage_uses_the_papers_own_full_mark(paper_out_of_50, enrolments):
    """
    BR-EXM-007 ★. Legacy's report card computed `($mark / 100) * 100` — a no-op
    that assumed every paper was out of 100, while `full_marks` was a real
    column that could differ. 30 out of 50 is 60%, not 30%.
    """
    marks_service.record_marks(
        paper=paper_out_of_50,
        entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "30"}],
    )
    result = ExamResult.objects.get()
    assert result.percentage == Decimal("60")


@pytest.mark.django_db
def test_percentage_is_none_when_absent(paper, enrolments):
    marks_service.record_marks(
        paper=paper, entries=[{"enrolment": enrolments[0].pk, "was_present": False}]
    )
    assert ExamResult.objects.get().percentage is None


@pytest.mark.django_db
def test_pass_is_measured_against_the_papers_pass_mark(paper_out_of_50, enrolments):
    marks_service.record_marks(
        paper=paper_out_of_50,
        entries=[
            {"enrolment": enrolments[0].pk, "marks_obtained": "20"},
            {"enrolment": enrolments[1].pk, "marks_obtained": "19"},
        ],
    )
    by_enrolment = {r.enrolment_id: r for r in ExamResult.objects.all()}
    assert by_enrolment[enrolments[0].pk].passed is True
    assert by_enrolment[enrolments[1].pk].passed is False


# ---------------------------------------------------------------- BR-EXM-008


@pytest.mark.django_db
def test_grade_lookup_matches_one_band(scale):
    """
    BR-EXM-008. Legacy took whatever row matched first, with no active filter and
    nothing preventing overlapping bands. GradeBand forbids overlap, so at most
    one band can match.
    """
    assert marks_service.grade_for(Decimal("85"), scale).name == "A"
    assert marks_service.grade_for(Decimal("75"), scale).name == "B"
    assert marks_service.grade_for(Decimal("39"), scale).name == "U"


@pytest.mark.django_db
def test_grade_lookup_at_band_boundaries(scale):
    assert marks_service.grade_for(Decimal("80"), scale).name == "A"
    assert marks_service.grade_for(Decimal("79.99"), scale).name == "B"


@pytest.mark.django_db
def test_grade_is_none_without_a_percentage(scale):
    assert marks_service.grade_for(None, scale) is None


@pytest.mark.django_db
def test_grade_is_none_when_no_scale_configured(db):
    assert marks_service.grade_for(Decimal("70")) is None


# ------------------------------------------------------------ BR-EXM-001/010


@pytest.mark.django_db
def test_exam_term_must_belong_to_its_year(year, db):
    from datetime import date as d

    from apps.schoolsettings.models import AcademicTerm, AcademicYear

    other_year = AcademicYear.objects.create(
        name="2027", start_date=d(2027, 1, 4), end_date=d(2027, 12, 3)
    )
    foreign_term = AcademicTerm.objects.create(
        year=other_year,
        name="Term 1",
        sequence=1,
        start_date=d(2027, 1, 4),
        end_date=d(2027, 4, 1),
    )
    exam = Exam(academic_year=year, term=foreign_term, name="Mismatched")
    with pytest.raises(ValidationError):
        exam.clean()


@pytest.mark.django_db
def test_report_card_requires_a_published_exam(exam, enrolments, paper, scale):
    """BR-EXM-010."""
    marks_service.record_marks(
        paper=paper, entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "70"}]
    )
    with pytest.raises(marks_service.ExaminationError) as exc:
        marks_service.report_card(enrolment=enrolments[0], exam=exam)
    assert exc.value.code == "exam_not_published"


# ------------------------------------------------------------------ reporting


@pytest.mark.django_db
def test_report_card_aggregates_across_papers_of_different_totals(
    exam, paper, paper_out_of_50, enrolments, scale
):
    """
    The aggregate must use real totals, not an average of percentages.
    70/100 + 30/50 = 100/150 = 66.67%.
    """
    marks_service.record_marks(
        paper=paper, entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "70"}]
    )
    marks_service.record_marks(
        paper=paper_out_of_50,
        entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "30"}],
    )
    exam.is_published = True
    exam.save(update_fields=["is_published"])

    card = marks_service.report_card(enrolment=enrolments[0], exam=exam)

    assert card["total_obtained"] == Decimal("100.00")
    assert card["total_possible"] == Decimal("150.00")
    assert card["overall_percentage"] == Decimal("66.67")
    assert card["overall_grade"] == "C"
    assert card["subjects_sat"] == 2


@pytest.mark.django_db
def test_absent_paper_is_excluded_from_the_aggregate(
    exam, paper, paper_out_of_50, enrolments, scale
):
    """
    An absence must not silently depress the average as a zero would — legacy
    could not make this distinction, because absence WAS a zero.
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

    assert card["total_possible"] == Decimal("100.00")   # the absent paper excluded
    assert card["overall_percentage"] == Decimal("80.00")
    assert card["subjects_absent"] == 1


@pytest.mark.django_db
def test_class_results_are_ranked(exam, paper, enrolments, scale):
    marks_service.record_marks(
        paper=paper,
        entries=[
            {"enrolment": enrolments[0].pk, "marks_obtained": "55"},
            {"enrolment": enrolments[1].pk, "marks_obtained": "88"},
            {"enrolment": enrolments[2].pk, "marks_obtained": "71"},
        ],
    )
    rows = marks_service.class_results(
        exam=exam, class_section=paper.class_section, scale=scale
    )
    assert [r["position"] for r in rows] == [1, 2, 3]
    assert rows[0]["percentage"] == Decimal("88.00")
    assert rows[0]["grade"] == "A"


@pytest.mark.django_db
def test_unmarked_learners_rank_last_without_a_position(exam, paper, enrolments, scale):
    marks_service.record_marks(
        paper=paper, entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "60"}]
    )
    rows = marks_service.class_results(
        exam=exam, class_section=paper.class_section, scale=scale
    )
    assert rows[0]["position"] == 1
    assert rows[-1]["position"] is None


@pytest.mark.django_db
def test_marks_sheet_lists_marked_and_unmarked(paper, enrolments):
    marks_service.record_marks(
        paper=paper, entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "50"}]
    )
    rows = marks_service.marks_sheet(paper)
    assert len(rows) == 3
    assert rows[0]["result"] is not None
    assert rows[1]["result"] is None


@pytest.mark.django_db
def test_marks_are_decimal_not_float(paper, enrolments):
    """Legacy `get_marks` was float(10,2)."""
    marks_service.record_marks(
        paper=paper, entries=[{"enrolment": enrolments[0].pk, "marks_obtained": "33.33"}]
    )
    value = ExamResult.objects.get().marks_obtained
    assert isinstance(value, Decimal)
    assert value == Decimal("33.33")


# ------------------------------------------------------- audit, 2026-12-07


@pytest.mark.django_db
def test_learners_with_the_same_percentage_share_a_position(exam, paper, enrolments, scale):
    """
    BR-EXM-011. Two learners on 88% were placed 1st and 2nd by list order.
    They share 1st, and the next learner is 3rd.
    """
    marks_service.record_marks(
        paper=paper,
        entries=[
            {"enrolment": enrolments[0].pk, "marks_obtained": "88"},
            {"enrolment": enrolments[1].pk, "marks_obtained": "71"},
            {"enrolment": enrolments[2].pk, "marks_obtained": "88"},
        ],
    )
    rows = marks_service.class_results(exam=exam, class_section=paper.class_section, scale=scale)
    assert [(r["percentage"], r["position"]) for r in rows] == [
        (Decimal("88.00"), 1), (Decimal("88.00"), 1), (Decimal("71.00"), 3)
    ]


@pytest.fixture
def whole_number_scale(db):
    """Bands typed as whole numbers, the way a school usually writes them."""
    scale = GradeScale.objects.create(name="Whole numbers", is_default=False)
    for name, lo, hi in [("A", 80, 100), ("B", 70, 79), ("C", 60, 69), ("U", 0, 59)]:
        GradeBand.objects.create(scale=scale, name=name, mark_from=Decimal(lo), mark_to=Decimal(hi))
    return scale


@pytest.mark.django_db
def test_a_percentage_between_whole_number_bands_gets_the_band_reached(whole_number_scale):
    """
    BR-EXM-012. 79.5% fell between B (70-79) and A (80-100) and got no grade
    at all. It has not reached 80, so it is a B.
    """
    assert marks_service.grade_for(Decimal("79.5"), whole_number_scale).name == "B"
    assert marks_service.grade_for(Decimal("79.99"), whole_number_scale).name == "B"
    assert marks_service.grade_for(Decimal("80"), whole_number_scale).name == "A"
    assert marks_service.grade_for(Decimal("59.9"), whole_number_scale).name == "U"


@pytest.mark.django_db
def test_a_real_gap_in_the_scale_still_gives_no_grade(db):
    """A gap of a whole mark or more is a mistake in the scale, not a rounding edge."""
    scale = GradeScale.objects.create(name="Gapped", is_default=False)
    GradeBand.objects.create(scale=scale, name="A", mark_from=Decimal(80), mark_to=Decimal(100))
    GradeBand.objects.create(scale=scale, name="B", mark_from=Decimal(70), mark_to=Decimal(75))
    assert marks_service.grade_for(Decimal("77"), scale) is None
