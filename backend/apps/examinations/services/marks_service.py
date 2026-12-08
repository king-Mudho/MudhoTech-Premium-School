"""
Marks entry, grading and report cards.

BR-EXM-002  One result per learner per paper; re-entering corrects it.
BR-EXM-003  Marks cannot exceed the paper's full mark.
BR-EXM-006  An absent learner has NO mark — not a zero.
BR-EXM-007  Percentage is computed against the paper's actual full mark.
BR-EXM-008  Grades come from the configured scale, matched on percentage.
BR-EXM-009  Only learners enrolled in the paper's class can be marked.
BR-EXM-010  Report cards are only produced for published exams.
BR-EXM-011  Learners on the same percentage share a position (1, 1, 3).
BR-EXM-012  A percentage between whole-number bands (79.5 between 70-79 and
            80-100) gets the band it has reached; a gap of a whole mark or
            more is a mistake in the scale and gives no grade.
"""

from decimal import Decimal

from django.db import transaction

from apps.academics.models import ClassTeacher, SubjectAllocation
from apps.examinations.models import ExamPaper, ExamResult
from apps.learners.models import Enrolment
from apps.schoolsettings.models import GradeBand, GradeScale


class ExaminationError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def may_access_paper_marks(user, paper):
    """Restrict marks to a current allocation, unless exam approval is granted."""
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser or user.has_module_action("examinations.exam", "approve"):
        return True
    return SubjectAllocation.objects.filter(
        teacher=user, academic_year_id=paper.exam.academic_year_id,
        class_section_id=paper.class_section_id, subject_id=paper.subject_id,
        is_active=True,
    ).exists()


def may_access_class_results(user, *, academic_year_id, class_section_id):
    """Full reports contain every subject, so require class or exam authority."""
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser or user.has_module_action("examinations.exam", "approve"):
        return True
    return ClassTeacher.objects.filter(teacher=user, academic_year_id=academic_year_id,
                                       class_section_id=class_section_id).exists()


def grade_for(percentage, scale=None):
    """
    BR-EXM-008. Legacy `Endofterm::get_grade_from_db()` did
    `WHERE mark_from <= mark AND mark_upto >= mark` and took whatever row came
    back first — no active filter, no scale, and nothing preventing overlapping
    or gapped bands. GradeBand (Foundation) forbids overlap, so at most one band
    can match; a gap returns None rather than a silently wrong grade.
    """
    if percentage is None:
        return None
    if scale is None:
        scale = GradeScale.objects.filter(is_default=True, is_active=True).first()
    if scale is None:
        return None
    # The highest band the percentage has reached.
    band = (
        GradeBand.objects.filter(scale=scale, mark_from__lte=percentage)
        .order_by("-mark_from")
        .first()
    )
    if band is None:
        return None
    if percentage <= band.mark_to:
        return band
    # BR-EXM-012. Bands are usually typed as whole numbers (B 70-79, A 80-100),
    # which leaves 79.01-79.99 in neither. Inside that last mark the learner
    # has reached B and not A; a wider gap is a hole in the scale.
    if percentage < band.mark_to + 1:
        return band
    return None


def marks_sheet(paper):
    """Every learner who should be marked, with their result if entered."""
    enrolments = (
        Enrolment.objects.filter(
            academic_year=paper.exam.academic_year,
            class_section=paper.class_section,
            is_active=True,
            learner__is_active=True,
        )
        .select_related("learner")
        .order_by("roll_no", "learner__last_name", "learner__first_name")
    )
    existing = {r.enrolment_id: r for r in ExamResult.objects.filter(paper=paper)}
    return [
        {"enrolment": e, "result": existing.get(e.pk)} for e in enrolments
    ]


@transaction.atomic
def record_marks(*, paper, entries, user=None):
    """
    Save a whole paper's marks in one call.

    `entries` is [{enrolment, marks_obtained (nullable), was_present, note}, ...].
    """
    if user is not None and (
        not user.is_authenticated or not user.has_module_action("examinations.mark", "change")
        or not may_access_paper_marks(user, paper)
    ):
        raise ExaminationError("paper_not_allocated", "You are not authorized to enter marks for this paper.")

    valid_ids = set(
        Enrolment.objects.filter(
            academic_year=paper.exam.academic_year,
            class_section=paper.class_section,
            is_active=True,
        ).values_list("id", flat=True)
    )

    created, updated = 0, 0

    for entry in entries:
        enrolment_id = entry["enrolment"]
        if enrolment_id not in valid_ids:  # BR-EXM-009
            raise ExaminationError(
                "learner_not_in_class",
                "One or more learners are not enrolled in this paper's class.",
            )

        was_present = entry.get("was_present", True)
        marks = entry.get("marks_obtained")

        # BR-EXM-006 — absence and a zero score are different facts.
        if not was_present:
            marks = None

        if marks is not None:
            marks = Decimal(str(marks))
            # BR-EXM-003 — legacy had no upper bound at all.
            if marks > paper.full_marks:
                raise ExaminationError(
                    "marks_exceed_full",
                    f"Marks ({marks}) exceed the paper's full mark "
                    f"({paper.full_marks}).",
                )
            if marks < 0:
                raise ExaminationError("marks_negative", "Marks cannot be negative.")

        _, was_created = ExamResult.objects.update_or_create(
            paper=paper,
            enrolment_id=enrolment_id,
            defaults={
                "marks_obtained": marks,
                "was_present": was_present,
                "note": entry.get("note", ""),
                "updated_by": user,
            },
        )
        created += 1 if was_created else 0
        updated += 0 if was_created else 1

    return {"created": created, "updated": updated}


def report_card(*, enrolment, exam, scale=None):
    """
    One learner's results across every paper in an exam.

    BR-EXM-010: only published exams produce a report card.
    BR-EXM-007: each subject's percentage uses that paper's own full mark.

    Absent papers are reported but excluded from the aggregate, so an absence
    does not silently depress the average as a zero would. Legacy could not make
    this distinction at all, because absence was stored as a zero mark.
    """
    if enrolment.academic_year_id != exam.academic_year_id:
        raise ExaminationError("exam_year_mismatch", "The enrolment and exam must belong to the same academic year.")
    if not exam.is_published:
        raise ExaminationError(
            "exam_not_published",
            "This exam has not been published, so report cards are not available.",
        )

    results = (
        ExamResult.objects.filter(paper__exam=exam, enrolment=enrolment)
        .select_related("paper__subject")
        .order_by("paper__subject__name")
    )

    subjects, total_obtained, total_possible = [], Decimal("0"), Decimal("0")

    for result in results:
        percentage = result.percentage
        band = grade_for(percentage, scale)
        subjects.append(
            {
                "subject": result.paper.subject.name,
                "full_marks": result.paper.full_marks,
                "pass_marks": result.paper.pass_marks,
                "marks_obtained": result.marks_obtained,
                "was_present": result.was_present,
                "percentage": (
                    percentage.quantize(Decimal("0.01")) if percentage is not None else None
                ),
                "grade": band.name if band else None,
                "grade_description": band.description if band else None,
                "passed": result.passed,
            }
        )
        if result.marks_obtained is not None:
            total_obtained += result.marks_obtained
            total_possible += result.paper.full_marks

    overall_percentage = (
        (total_obtained / total_possible * Decimal("100")).quantize(Decimal("0.01"))
        if total_possible
        else None
    )
    overall_band = grade_for(overall_percentage, scale)

    return {
        "learner": enrolment.learner.full_name,
        "admission_no": enrolment.learner.admission_no,
        "class_section": str(enrolment.class_section),
        "exam": exam.name,
        "academic_year": exam.academic_year.name,
        "term": exam.term.name if exam.term_id else None,
        "subjects": subjects,
        "total_obtained": total_obtained,
        "total_possible": total_possible,
        "overall_percentage": overall_percentage,
        "overall_grade": overall_band.name if overall_band else None,
        "subjects_sat": sum(1 for s in subjects if s["was_present"]),
        "subjects_absent": sum(1 for s in subjects if not s["was_present"]),
    }


def class_results(*, exam, class_section, scale=None):
    """
    Ranked results for a whole class-section.

    Ranking uses the aggregate percentage, so learners who sat different numbers
    of papers are still comparable — and absent papers do not count as zeros.
    """
    enrolments = (
        Enrolment.objects.filter(
            academic_year=exam.academic_year, class_section=class_section, is_active=True
        )
        .select_related("learner")
        .order_by("roll_no")
    )

    rows = []
    for enrolment in enrolments:
        results = ExamResult.objects.filter(
            paper__exam=exam, enrolment=enrolment
        ).select_related("paper")

        obtained = sum(
            (r.marks_obtained for r in results if r.marks_obtained is not None),
            Decimal("0"),
        )
        possible = sum(
            (r.paper.full_marks for r in results if r.marks_obtained is not None),
            Decimal("0"),
        )
        percentage = (
            (obtained / possible * Decimal("100")).quantize(Decimal("0.01"))
            if possible
            else None
        )
        band = grade_for(percentage, scale)

        rows.append(
            {
                "enrolment": enrolment.pk,
                "learner": enrolment.learner.full_name,
                "admission_no": enrolment.learner.admission_no,
                "roll_no": enrolment.roll_no,
                "total_obtained": obtained,
                "total_possible": possible,
                "percentage": percentage,
                "grade": band.name if band else None,
                "papers_marked": results.count(),
            }
        )

    # Rank by percentage, unmarked learners last.
    ranked = sorted(
        rows, key=lambda r: (r["percentage"] is None, -(r["percentage"] or Decimal("0")))
    )
    # BR-EXM-011. Equal percentages share a position, and the next one skips
    # (1, 1, 3), as a school reports it.
    previous = None
    for index, row in enumerate(ranked, start=1):
        if row["percentage"] is None:
            row["position"] = None
            continue
        if previous is None or row["percentage"] != previous["percentage"]:
            row["position"] = index
        else:
            row["position"] = previous["position"]
        previous = row

    return ranked
