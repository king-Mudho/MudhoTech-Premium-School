"""
Attendance against exam performance.

★ Legacy called this `attendancevspass` and put it under "LSA". Its two
cross-domain reports — `lsa/attendancevspass.php` and
`lsa/healthyratingvsaveragescore.php` — are the only BI views that are **not**
copies of the balance sheet, and the only ones that attempt an actual analysis.
The sidebar also links `dropoutvswellnessindex`, for which **no method exists**
— a menu entry to a 404.

This is the one report in the BI suite worth rebuilding on its merits: a school
genuinely wants to know whether the learners who miss school do worse.

The rule this module holds itself to is that **a correlation is a claim**, and a
claim needs a sample. Below a floor, the figure is refused rather than printed:
a coefficient over four learners is noise with a decimal point, and legacy's
version would have drawn it as confidently as one over four hundred.

BR-BI-006  A correlation is reported with its sample size, or not at all.
BR-BI-007  A learner with no attendance record and a learner with 100%
           attendance are different things; the first is excluded, not counted
           as zero.
"""

from __future__ import annotations

from statistics import fmean

#: Below this many learners, the coefficient is not reported. Chosen because it
#: is the point at which a single outlier stops being able to flip the sign.
MINIMUM_SAMPLE = 10


class InsightError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _pearson(xs, ys):
    """
    The correlation coefficient, or None when it is not defined.

    Undefined when either series has no spread — if every learner has the same
    attendance, there is nothing for performance to vary *with*, and a divide by
    zero is the arithmetic saying so.
    """
    n = len(xs)
    if n < 2:
        return None
    mean_x, mean_y = fmean(xs), fmean(ys)
    dx = [x - mean_x for x in xs]
    dy = [y - mean_y for y in ys]
    numerator = sum(a * b for a, b in zip(dx, dy))
    denominator = (sum(a * a for a in dx) ** 0.5) * (sum(b * b for b in dy) ** 0.5)
    if denominator == 0:
        return None
    return round(numerator / denominator, 4)


def describe(coefficient) -> str:
    """Plain words for a number most readers will not interpret correctly."""
    if coefficient is None:
        return "No relationship can be measured."
    magnitude = abs(coefficient)
    strength = (
        "strong" if magnitude >= 0.7
        else "moderate" if magnitude >= 0.4
        else "weak" if magnitude >= 0.2
        else "very weak or none"
    )
    if magnitude < 0.2:
        return "Very weak or no relationship in this data."
    direction = "higher" if coefficient > 0 else "lower"
    return (
        f"A {strength} relationship: learners who attend more tend to score "
        f"{direction}. This describes what happened, not what caused it."
    )


def _learner_rows(*, year, date_from, date_to, class_section=None):
    from apps.attendance.models import LearnerAttendance
    from apps.examinations.models import ExamResult
    from apps.learners.models import Enrolment

    enrolments = Enrolment.objects.filter(
        academic_year=year, is_active=True, learner__is_active=True
    ).select_related("learner", "class_section")
    if class_section is not None:
        enrolments = enrolments.filter(class_section=class_section)

    rows = []
    for enrolment in enrolments:
        marks = LearnerAttendance.objects.filter(
            enrolment=enrolment,
            date__gte=date_from,
            date__lte=date_to,
            attendance_type__is_excluded_from_rate=False,
        )
        counted = marks.count()
        # ★ BR-BI-007. No register taken for this learner is not 0% attendance.
        if counted == 0:
            continue
        present = marks.filter(attendance_type__counts_as_absence=False).count()
        attendance_rate = present / counted * 100

        results = ExamResult.objects.filter(
            enrolment=enrolment,
            was_present=True,
            marks_obtained__isnull=False,
            paper__full_marks__gt=0,
        ).select_related("paper")
        percentages = [
            float(result.marks_obtained) / float(result.paper.full_marks) * 100
            for result in results
        ]
        if not percentages:
            # A learner with no marks has no performance to correlate against.
            continue

        rows.append(
            {
                "learner": enrolment.learner.full_name,
                "admission_no": enrolment.learner.admission_no,
                "class_section": str(enrolment.class_section),
                "attendance_rate": round(attendance_rate, 2),
                "average_score": round(fmean(percentages), 2),
                "results_counted": len(percentages),
                "days_counted": counted,
            }
        )
    return rows


def attendance_vs_performance(
    *, year, date_from, date_to, class_section=None
):
    """
    ★ BR-BI-006. The analysis, with its sample size and its caveats attached.

    Legacy's `attendancevspass` drew the chart whatever the sample was.
    """
    if date_to < date_from:
        raise InsightError(
            "range_backwards", "The end of the period is before its start."
        )

    rows = _learner_rows(
        year=year, date_from=date_from, date_to=date_to, class_section=class_section
    )
    rows.sort(key=lambda row: row["attendance_rate"])

    attendance = [row["attendance_rate"] for row in rows]
    scores = [row["average_score"] for row in rows]

    enough = len(rows) >= MINIMUM_SAMPLE
    coefficient = _pearson(attendance, scores) if enough else None

    return {
        "date_from": date_from,
        "date_to": date_to,
        "academic_year": year.name,
        "class_section": str(class_section) if class_section else None,
        "rows": rows,
        "sample": len(rows),
        "minimum_sample": MINIMUM_SAMPLE,
        #: ★ False when the sample is too small. The UI shows the scatter and
        #: withholds the claim, rather than printing a confident number.
        "reportable": enough and coefficient is not None,
        "coefficient": coefficient,
        "interpretation": (
            describe(coefficient)
            if enough
            else (
                f"Only {len(rows)} learner{'' if len(rows) == 1 else 's'} have "
                f"both attendance and marks in this period. At least "
                f"{MINIMUM_SAMPLE} are needed before a relationship means "
                "anything."
            )
        ),
        "mean_attendance": round(fmean(attendance), 2) if rows else None,
        "mean_score": round(fmean(scores), 2) if rows else None,
        "excluded_note": (
            "Learners with no attendance recorded, or no marks recorded, are "
            "left out rather than counted as zero."
        ),
    }
