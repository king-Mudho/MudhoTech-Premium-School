"""
Homework: assignment and per-learner evaluation.

Legacy reference (re-verified against mks/ during Protocol Step 1):

| Legacy                | Here                | Note |
|-----------------------|---------------------|------|
| `homework`            | Homework            | now year-scoped (BR-HW-001) |
| `homework_evaluation` | HomeworkEvaluation  | now constrained + unique |

Scope note: legacy homework is **assign + teacher records completion**. There is
no learner-side submission anywhere in `Homework.php` — `homework_evaluation` is
the teacher marking each learner Complete/Incomplete. That scope is preserved;
a submission workflow would be new functionality, not parity.
"""

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.core.models import AuditedModel
from apps.homework.storage import PrivateHomeworkStorage


class EvaluationStatus(models.TextChoices):
    """
    BR-HW-004. Legacy `homework_evaluation.status` was `varchar(100)` free text;
    only 'Complete' and 'Incomplete' were ever written, with nothing enforcing it.
    """

    COMPLETE = "complete", "Complete"
    INCOMPLETE = "incomplete", "Incomplete"
    NOT_SUBMITTED = "not_submitted", "Not submitted"
    EXCUSED = "excused", "Excused"


class Homework(AuditedModel):
    """
    A piece of work set for one class-section in one subject.

    BR-HW-001 (Improve). Legacy `homework` had `class_id` and `section_id` but
    **no session column**, and `Homework_model` joined `student_session` on
    class+section with no session filter — so learners from *every past year*
    who were ever in that class-section appeared on the evaluation list. The
    `group_by(student_id)` masked the duplicate rows without fixing the cause.
    """

    academic_year = models.ForeignKey(
        "schoolsettings.AcademicYear",
        on_delete=models.PROTECT,
        related_name="homework",
    )
    class_section = models.ForeignKey(
        "academics.ClassSection", on_delete=models.PROTECT, related_name="homework"
    )
    subject = models.ForeignKey(
        "academics.Subject", on_delete=models.PROTECT, related_name="homework"
    )
    assigned_by = models.ForeignKey(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="homework_assigned",
    )

    title = models.CharField(max_length=200)
    #: Legacy was varchar(500) — too short for real instructions.
    description = models.TextField(blank=True)
    attachment = models.FileField(upload_to="homework/", null=True, blank=True)

    assigned_on = models.DateField(default=timezone.localdate)
    due_on = models.DateField()
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("-assigned_on", "-id")
        verbose_name_plural = "homework"
        constraints = [
            # BR-HW-002: legacy validated neither date and `submit_date` was
            # `date NOT NULL` with no default, so zero-dates were routine.
            models.CheckConstraint(
                condition=models.Q(due_on__gte=models.F("assigned_on")),
                name="homework_due_on_or_after_assigned",
            )
        ]
        indexes = [
            models.Index(fields=("academic_year", "class_section")),
            models.Index(fields=("due_on",)),
        ]

    def __str__(self):
        return f"{self.title} — {self.class_section} ({self.subject})"

    def clean(self):
        if self.assigned_on and self.due_on and self.due_on < self.assigned_on:
            raise ValidationError(
                {"due_on": "The due date cannot be before the date assigned."}
            )

    @property
    def is_overdue(self):
        return self.due_on < timezone.localdate()


class HomeworkEvaluation(AuditedModel):
    """
    One learner's outcome for one piece of homework.

    Attached to Enrolment rather than the learner, so an evaluation is anchored
    to the year and class the learner was actually in — the same grain used by
    Attendance. Legacy stored a bare `student_id`.
    """

    homework = models.ForeignKey(
        Homework, on_delete=models.CASCADE, related_name="evaluations"
    )
    enrolment = models.ForeignKey(
        "learners.Enrolment", on_delete=models.CASCADE, related_name="homework_evaluations"
    )
    status = models.CharField(max_length=20, choices=EvaluationStatus.choices)
    remark = models.CharField(max_length=250, blank=True)
    evaluated_on = models.DateField(default=timezone.localdate)
    evaluated_by = models.ForeignKey(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="homework_evaluated",
    )

    class Meta:
        ordering = ("homework", "enrolment__roll_no")
        constraints = [
            # BR-HW-003: legacy had no constraint, so re-evaluating a learner
            # inserted a second row and the report counted both.
            models.UniqueConstraint(
                fields=("homework", "enrolment"), name="uniq_evaluation_per_learner"
            )
        ]

    def __str__(self):
        return f"{self.enrolment.learner.full_name} · {self.get_status_display()}"


class HomeworkSubmission(AuditedModel):
    homework = models.ForeignKey(Homework, on_delete=models.PROTECT, related_name="submissions")
    enrolment = models.ForeignKey("learners.Enrolment", on_delete=models.PROTECT, related_name="homework_submissions")
    answer = models.TextField(blank=True)
    attachment = models.FileField(upload_to="homework_submissions/", storage=PrivateHomeworkStorage(), null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        constraints = [models.UniqueConstraint(fields=("homework", "enrolment"), name="uniq_homework_submission_per_enrolment")]
