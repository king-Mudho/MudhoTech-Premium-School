"""
Academic structure: class levels, sections, subjects, allocation, timetable.

Legacy reference (re-verified against mks/ during Protocol Step 1):

| Legacy                          | Here                | Note |
|---------------------------------|---------------------|------|
| `classes`                       | ClassLevel          | UI called it "Learner Level" (Classes.php:18) |
| `sections`                      | Section             | |
| `class_sections`                | ClassSection        | |
| `subjects`                      | Subject             | |
| `teacher_subjects`              | SubjectAllocation   | session-scoped in legacy; year-scoped here |
| `class_teacher`                 | ClassTeacher        | NOT session-scoped in legacy — fixed (BR-ACAD-007) |
| `timetables`                    | TimetableSlot       | varchar times, zero clash checks — fixed (BR-ACAD-008) |

Academic years and terms already exist in apps.schoolsettings (Foundation).
"""

from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import AuditedModel
from apps.schoolsettings.models import AcademicYear


class ClassLevel(AuditedModel):
    """
    A year group / form / grade. Legacy `classes`.

    BR-ACAD-001: legacy enforced name uniqueness through a custom
    `class_exists` validator (Class_model). Enforced by the database here.
    BR-ACAD-010: legacy had no ordering column, so classes listed by insertion
    id and "Grade 10" could sort before "Grade 2".
    """

    name = models.CharField(max_length=64, unique=True)
    sequence = models.PositiveIntegerField(
        default=0, help_text="Display and progression order, e.g. Grade 1 = 1."
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("sequence", "name")
        verbose_name = "class level"

    def __str__(self):
        return self.name


class Section(AuditedModel):
    """
    A stream within a class level, e.g. A / B / Blue.

    BR-ACAD-004: legacy validated class-name uniqueness but NOT section-name
    uniqueness, so duplicate sections were possible. Enforced here.
    """

    name = models.CharField(max_length=64, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class ClassSection(AuditedModel):
    """
    A teachable unit: one class level × one section, e.g. "Grade 4 B".

    BR-ACAD-002: legacy created a class together with at least one section in a
    single transaction (Classsection_model::add). Preserved — see
    services/structure_service.create_class_level().
    BR-ACAD-003: legacy manually deleted class_sections when a class was removed
    (Class_model::remove) because there were no foreign keys. Now a real cascade.
    """

    class_level = models.ForeignKey(
        ClassLevel, on_delete=models.CASCADE, related_name="class_sections"
    )
    section = models.ForeignKey(
        Section, on_delete=models.PROTECT, related_name="class_sections"
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("class_level__sequence", "section__name")
        constraints = [
            models.UniqueConstraint(
                fields=("class_level", "section"), name="uniq_class_level_section"
            )
        ]

    def __str__(self):
        return f"{self.class_level.name} {self.section.name}"


class SubjectType(models.TextChoices):
    THEORY = "theory", "Theory"
    PRACTICAL = "practical", "Practical"


class Subject(AuditedModel):
    """
    Legacy `subjects`. Observed types in production data: Theory, Practical.

    BR-ACAD-005: legacy `code` was a plain varchar — not unique, and blank for
    several live subjects. Unique here *when supplied*, still optional.
    """

    name = models.CharField(max_length=128, unique=True)
    code = models.CharField(max_length=32, blank=True)
    subject_type = models.CharField(
        max_length=16, choices=SubjectType.choices, default=SubjectType.THEORY
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=("code",),
                condition=~models.Q(code=""),
                name="uniq_subject_code_when_set",
            )
        ]

    def __str__(self):
        return self.name


class SubjectAllocation(AuditedModel):
    """
    Who teaches which subject to which class-section, in a given year.
    Legacy `teacher_subjects`.

    The timetable hangs off this row, exactly as in the legacy schema — so a
    slot cannot exist without a teacher, subject and class-section behind it.
    """

    academic_year = models.ForeignKey(
        AcademicYear, on_delete=models.CASCADE, related_name="subject_allocations"
    )
    class_section = models.ForeignKey(
        ClassSection, on_delete=models.CASCADE, related_name="subject_allocations"
    )
    subject = models.ForeignKey(
        Subject, on_delete=models.PROTECT, related_name="allocations"
    )
    teacher = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="subject_allocations",
        limit_choices_to={"user_type": "staff"},
    )
    note = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("academic_year", "class_section", "subject__name")
        constraints = [
            models.UniqueConstraint(
                fields=("academic_year", "class_section", "subject"),
                name="uniq_subject_per_class_section_year",
            )
        ]
        indexes = [
            models.Index(fields=("academic_year", "teacher")),
            models.Index(fields=("academic_year", "class_section")),
        ]

    def __str__(self):
        return f"{self.class_section} · {self.subject} · {self.teacher}"


class ClassTeacher(AuditedModel):
    """
    The class teacher (form teacher) for a class-section in a given year.
    Legacy `class_teacher`.

    BR-ACAD-007 (Improve): the legacy table had only class_id/staff_id/section_id
    with NO session column — so a class teacher assignment silently carried over
    into every future academic year, while subject allocation *was* session
    scoped. Year-scoped here, consistent with SubjectAllocation.
    """

    academic_year = models.ForeignKey(
        AcademicYear, on_delete=models.CASCADE, related_name="class_teachers"
    )
    class_section = models.ForeignKey(
        ClassSection, on_delete=models.CASCADE, related_name="class_teachers"
    )
    teacher = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="class_teacher_roles",
        limit_choices_to={"user_type": "staff"},
    )
    is_primary = models.BooleanField(
        default=True, help_text="The lead class teacher, as opposed to an assistant."
    )

    class Meta:
        ordering = ("academic_year", "class_section")
        constraints = [
            models.UniqueConstraint(
                fields=("academic_year", "class_section", "teacher"),
                name="uniq_class_teacher_assignment",
            ),
            # At most one primary class teacher per class-section per year.
            models.UniqueConstraint(
                fields=("academic_year", "class_section"),
                condition=models.Q(is_primary=True),
                name="uniq_primary_class_teacher",
            ),
        ]

    def __str__(self):
        return f"{self.class_section} · {self.teacher}"


class DayOfWeek(models.IntegerChoices):
    MONDAY = 1, "Monday"
    TUESDAY = 2, "Tuesday"
    WEDNESDAY = 3, "Wednesday"
    THURSDAY = 4, "Thursday"
    FRIDAY = 5, "Friday"
    SATURDAY = 6, "Saturday"
    SUNDAY = 7, "Sunday"


class TimetableSlot(AuditedModel):
    """
    A scheduled period. Legacy `timetables`.

    BR-ACAD-008 (Deprecate + Improve). The legacy table stored `day_name`,
    `start_time` and `end_time` as varchar(50) and the controller
    (admin/Timetable.php) performed NO clash validation of any kind — so the
    same teacher, room, or class-section could be double-booked silently, and
    the times could not even be compared in SQL.

    Here: real DateTimeField-free time columns, an ordered-time check
    constraint, and clash detection for teacher, class-section and room in
    services/timetable_service.py.
    """

    allocation = models.ForeignKey(
        SubjectAllocation, on_delete=models.CASCADE, related_name="timetable_slots"
    )
    day_of_week = models.PositiveSmallIntegerField(choices=DayOfWeek.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()
    room = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ("day_of_week", "start_time")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="timetableslot_end_after_start",
            )
        ]
        indexes = [
            models.Index(fields=("day_of_week", "start_time")),
        ]

    def __str__(self):
        return f"{self.get_day_of_week_display()} {self.start_time}–{self.end_time}"

    def clean(self):
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError({"end_time": "End time must be after the start time."})
