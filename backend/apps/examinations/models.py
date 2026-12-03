"""
Examinations and results.

Legacy reference (re-verified against mks/ during Protocol Step 1):

| Legacy           | Here          | Note |
|------------------|---------------|------|
| `exams`          | Exam          | `sesion_id` *(sic)*; now year AND term scoped |
| `exam_schedules` | ExamPaper     | one subject sitting; varchar times → TimeField |
| `exam_results`   | ExamResult    | now unique, Decimal, and marks are bounded |
| `grades`         | *(Foundation)* | GradeScale/GradeBand already exist in schoolsettings |

The two defects that shaped this module:

* BR-EXM-003 — `admin/Mark.php` wrote whatever `get_marks` the form posted with
  **no upper bound at all**, so a learner could be recorded as scoring 150 out
  of 100 and every downstream percentage would be wrong.
* BR-EXM-006 — the same controller initialised `get_marks = 0` and only
  overwrote it if a value was posted, so an absent learner was indistinguishable
  from one who sat the paper and scored nothing.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import AuditedModel

#: Marks are Decimal, never float. Legacy `exam_results.get_marks` was
#: `float(10,2)`; binary float is the wrong type for a value that is summed,
#: averaged and compared against a pass mark.
MARK_MAX_DIGITS = 7
MARK_DECIMAL_PLACES = 2


def mark_field(**kwargs):
    kwargs.setdefault("max_digits", MARK_MAX_DIGITS)
    kwargs.setdefault("decimal_places", MARK_DECIMAL_PLACES)
    kwargs.setdefault("validators", [MinValueValidator(Decimal("0"))])
    return models.DecimalField(**kwargs)


class Exam(AuditedModel):
    """
    An examination event, e.g. "Term 1 End of Term".

    BR-EXM-001 (Improve): legacy `exams` carried only `sesion_id` (misspelled),
    so exams were scoped to the academic year but not the term — even though
    reporting and billing are both term-based.
    """

    academic_year = models.ForeignKey(
        "schoolsettings.AcademicYear", on_delete=models.PROTECT, related_name="exams"
    )
    term = models.ForeignKey(
        "schoolsettings.AcademicTerm",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="exams",
    )
    name = models.CharField(max_length=200)
    note = models.TextField(blank=True)
    #: Results are hidden from report cards until the exam is published.
    is_published = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("-academic_year__start_date", "term__sequence", "name")
        constraints = [
            models.UniqueConstraint(
                fields=("academic_year", "term", "name"), name="uniq_exam_per_term"
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.academic_year.name})"

    def clean(self):
        if self.term_id and self.academic_year_id and self.term.year_id != self.academic_year_id:
            raise ValidationError(
                {"term": "That term does not belong to the selected academic year."}
            )


class ExamPaper(AuditedModel):
    """
    One subject sitting for one class-section within an exam.
    Legacy `exam_schedules`.

    Legacy hung this off `teacher_subject_id`, which meant the paper inherited
    whoever happened to be allocated the subject. Here the class-section and
    subject are explicit, so a paper survives a change of teacher.
    """

    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="papers")
    class_section = models.ForeignKey(
        "academics.ClassSection", on_delete=models.PROTECT, related_name="exam_papers"
    )
    subject = models.ForeignKey(
        "academics.Subject", on_delete=models.PROTECT, related_name="exam_papers"
    )

    date_of_exam = models.DateField(null=True, blank=True)
    #: Legacy `start_to` / `end_from` were varchar(50) — and misnamed.
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    room = models.CharField(max_length=64, blank=True)

    full_marks = mark_field(default=Decimal("100.00"))
    pass_marks = mark_field(default=Decimal("40.00"))
    note = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("exam", "class_section", "subject__name")
        constraints = [
            models.UniqueConstraint(
                fields=("exam", "class_section", "subject"),
                name="uniq_paper_per_exam_class_subject",
            ),
            # BR-EXM-004: legacy let pass_marks exceed full_marks.
            models.CheckConstraint(
                condition=models.Q(pass_marks__lte=models.F("full_marks")),
                name="exampaper_pass_lte_full",
            ),
            models.CheckConstraint(
                condition=models.Q(full_marks__gt=0), name="exampaper_full_marks_positive"
            ),
        ]

    def __str__(self):
        return f"{self.exam.name} · {self.class_section} · {self.subject.name}"

    def clean(self):
        errors = {}
        if self.pass_marks is not None and self.full_marks is not None:
            if self.pass_marks > self.full_marks:
                errors["pass_marks"] = "The pass mark cannot exceed the full mark."
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            errors["end_time"] = "End time must be after the start time."
        if errors:
            raise ValidationError(errors)


class ExamResult(AuditedModel):
    """
    One learner's outcome on one paper.

    Attached to Enrolment rather than the learner — the same grain as Attendance
    and Homework — so a result is anchored to the year and class the learner sat
    it in. Legacy stored a bare `student_id`.
    """

    paper = models.ForeignKey(
        ExamPaper, on_delete=models.CASCADE, related_name="results"
    )
    enrolment = models.ForeignKey(
        "learners.Enrolment", on_delete=models.CASCADE, related_name="exam_results"
    )

    #: BR-EXM-006: NULL when the learner did not sit the paper. Legacy defaulted
    #: to 0, making "absent" indistinguishable from "scored nothing".
    marks_obtained = mark_field(null=True, blank=True, default=None)
    was_present = models.BooleanField(default=True)
    note = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ("paper", "enrolment__roll_no")
        constraints = [
            # BR-EXM-002: legacy had no such constraint, so a learner could hold
            # two marks for one paper and the totals would count both.
            models.UniqueConstraint(
                fields=("paper", "enrolment"), name="uniq_result_per_learner_paper"
            ),
            # BR-EXM-006: an absent learner cannot also have a mark.
            models.CheckConstraint(
                condition=models.Q(was_present=True) | models.Q(marks_obtained__isnull=True),
                name="examresult_absent_has_no_marks",
            ),
        ]
        indexes = [models.Index(fields=("enrolment", "paper"))]

    def __str__(self):
        return f"{self.enrolment.learner.full_name} · {self.paper.subject.name}"

    def clean(self):
        # BR-EXM-003 — the defect this module turns on. Legacy applied no upper
        # bound whatsoever, so 150/100 was accepted and every percentage derived
        # from it was wrong.
        if self.marks_obtained is not None and self.paper_id:
            if self.marks_obtained > self.paper.full_marks:
                raise ValidationError(
                    {
                        "marks_obtained": (
                            f"Marks cannot exceed the paper's full mark "
                            f"({self.paper.full_marks})."
                        )
                    }
                )

    @property
    def percentage(self):
        """
        BR-EXM-007. Legacy's report card computed `($mark / 100) * 100` — a
        no-op that assumed every paper was out of 100, while `full_marks` was a
        real column that could differ.
        """
        if self.marks_obtained is None or not self.paper.full_marks:
            return None
        return (self.marks_obtained / self.paper.full_marks) * Decimal("100")

    @property
    def passed(self):
        if self.marks_obtained is None:
            return False
        return self.marks_obtained >= self.paper.pass_marks


class ReportCard(AuditedModel):
    """
    A learner's report card for a term (one exam) or a year (one exam per term).

    BR-EXM-011  A draft is computed live from the marks register; publishing
                freezes the computed values, the comments and the drawn pages,
                with a SHA-256 of the pages, so a later mark change or layout
                change cannot restate a report a family has received.
    BR-EXM-012  A published report is never edited. A correction is a new
                version that supersedes it when that version is published.
    BR-EXM-013  At most one draft and one published report per learner and
                exam (term) or per learner and year (annual).
    """

    class Kind(models.TextChoices):
        TERM = "term", "Term"
        ANNUAL = "annual", "Annual"

    class Level(models.TextChoices):
        PRIMARY = "primary", "Primary"
        SECONDARY = "secondary", "Secondary"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        SUPERSEDED = "superseded", "Superseded"

    enrolment = models.ForeignKey(
        "learners.Enrolment", on_delete=models.PROTECT, related_name="report_cards"
    )
    academic_year = models.ForeignKey(
        "schoolsettings.AcademicYear", on_delete=models.PROTECT, related_name="report_cards"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    level = models.CharField(max_length=10, choices=Level.choices)
    #: The exam a term report is drawn from. Empty for annual reports.
    exam = models.ForeignKey(
        Exam, null=True, blank=True, on_delete=models.PROTECT, related_name="report_cards"
    )
    #: Annual reports: the exam chosen for each term, in term order.
    annual_exams = models.ManyToManyField(Exam, blank=True, related_name="annual_report_cards")

    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    version = models.PositiveSmallIntegerField(default=1)
    supersedes = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="superseded_by"
    )
    correction_reason = models.CharField(max_length=400, blank=True)

    #: Learning habits (primary) or academic guidance (secondary).
    notes = models.TextField(blank=True)
    class_teacher_comment = models.TextField(blank=True)
    headteacher_comment = models.TextField(blank=True)
    next_term_begins = models.DateField(null=True, blank=True)

    #: Frozen at publication. Empty while a draft.
    snapshot = models.JSONField(default=dict, blank=True)
    pages = models.JSONField(default=list, blank=True)
    artwork_sha256 = models.CharField(max_length=64, blank=True)
    layout_revision = models.CharField(max_length=32, blank=True)
    published_on = models.DateField(null=True, blank=True)
    published_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.PROTECT,
        related_name="published_report_cards",
    )

    class Meta:
        ordering = ("-academic_year__start_date", "enrolment__roll_no", "-version")
        constraints = [
            models.UniqueConstraint(
                fields=("enrolment", "exam", "status"),
                condition=models.Q(kind="term", status__in=("draft", "published")),
                name="uniq_term_report_per_status",
            ),
            models.UniqueConstraint(
                fields=("enrolment", "academic_year", "status"),
                condition=models.Q(kind="annual", status__in=("draft", "published")),
                name="uniq_annual_report_per_status",
            ),
            models.CheckConstraint(
                condition=(models.Q(kind="term", exam__isnull=False)
                           | models.Q(kind="annual", exam__isnull=True)),
                name="reportcard_term_has_exam",
            ),
        ]
        indexes = [models.Index(fields=("academic_year", "kind", "status"))]

    def __str__(self):
        return f"{self.enrolment.learner.full_name} · {self.get_kind_display()} report v{self.version}"
