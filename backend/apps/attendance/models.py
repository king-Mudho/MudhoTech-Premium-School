"""
Attendance for learners and staff.

Legacy reference (re-verified against mks/ during Protocol Step 1):

| Legacy                    | Here              | Note |
|---------------------------|-------------------|------|
| `attendence_type` *(sic)* | AttendanceType    | merged with the staff table below |
| `staff_attendance_type`   | AttendanceType    | near-identical duplicate |
| `student_attendences`     | LearnerAttendance | now unique per (enrolment, date) |
| `staff_attendance`        | StaffAttendance   | now unique per (staff, date) |

Two defects drove most of this design:

* BR-ATT-001 — legacy `key_value` stored **raw HTML** in the database, e.g.
  `<b class="text text-success">P</b>`. Presentation markup does not belong in
  a data column; it cannot be restyled, translated, or rendered anywhere that
  is not HTML.
* BR-ATT-002 — neither attendance table had a unique constraint, so the same
  learner could be marked several times for one day. Legacy relied entirely on
  a hidden `attendendence_id` form field being correct.
"""

from django.db import models

from apps.core.models import AuditedModel


class AttendanceCode(models.TextChoices):
    """
    Semantic codes. Legacy hardcoded `attendence_type_id = 5` for Holiday in the
    controller and read the "absent" id from a config file — magic numbers tied
    to seed-data ids. Behaviour keys off these codes instead.
    """

    PRESENT = "present", "Present"
    ABSENT = "absent", "Absent"
    LATE = "late", "Late"
    LATE_EXCUSED = "late_excused", "Late with excuse"
    HALF_DAY = "half_day", "Half day"
    HOLIDAY = "holiday", "Holiday"


class AppliesTo(models.TextChoices):
    LEARNER = "learner", "Learners"
    STAFF = "staff", "Staff"
    BOTH = "both", "Learners and staff"


class AttendanceType(AuditedModel):
    """
    One table for both registers. Legacy had two with identical structure and
    near-identical rows (Present / Late / Absent / Half Day / Holiday).
    """

    code = models.CharField(max_length=20, choices=AttendanceCode.choices, unique=True)
    name = models.CharField(max_length=64)
    #: A short letter for the register grid — "P", "A". **Plain text, never markup.**
    short_code = models.CharField(max_length=4)
    applies_to = models.CharField(
        max_length=10, choices=AppliesTo.choices, default=AppliesTo.BOTH
    )
    #: Drives the guardian notification (BR-ATT-006).
    counts_as_absence = models.BooleanField(default=False)
    #: Holidays are not a mark against anyone; excluded from attendance rates.
    is_excluded_from_rate = models.BooleanField(default=False)
    sequence = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("sequence", "name")

    def __str__(self):
        return self.name


class LearnerAttendance(AuditedModel):
    """
    One mark, for one learner, on one day.

    Attached to Enrolment — not to the learner directly — exactly as legacy
    attached to `student_session_id`. That keeps a mark tied to the year and
    class the learner was actually in.
    """

    enrolment = models.ForeignKey(
        "learners.Enrolment", on_delete=models.CASCADE, related_name="attendance"
    )
    date = models.DateField(db_index=True)
    attendance_type = models.ForeignKey(
        AttendanceType, on_delete=models.PROTECT, related_name="learner_marks"
    )
    remark = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ("-date", "enrolment__roll_no")
        constraints = [
            # BR-ATT-002: legacy had no such constraint.
            models.UniqueConstraint(
                fields=("enrolment", "date"), name="uniq_learner_attendance_per_day"
            )
        ]
        indexes = [models.Index(fields=("date", "attendance_type"))]

    def __str__(self):
        return f"{self.enrolment.learner.full_name} · {self.date} · {self.attendance_type.name}"


class StaffAttendance(AuditedModel):
    """One mark, for one staff member, on one day."""

    staff = models.ForeignKey(
        "staff.StaffProfile", on_delete=models.CASCADE, related_name="attendance"
    )
    date = models.DateField(db_index=True)
    attendance_type = models.ForeignKey(
        AttendanceType, on_delete=models.PROTECT, related_name="staff_marks"
    )
    remark = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ("-date", "staff__employee_id")
        constraints = [
            models.UniqueConstraint(
                fields=("staff", "date"), name="uniq_staff_attendance_per_day"
            )
        ]
        indexes = [models.Index(fields=("date", "attendance_type"))]

    def __str__(self):
        return f"{self.staff.full_name} · {self.date} · {self.attendance_type.name}"
