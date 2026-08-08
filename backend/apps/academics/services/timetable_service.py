"""
Timetable scheduling rules.

BR-ACAD-008 (Deprecate + Improve). The legacy system stored `day_name`,
`start_time` and `end_time` as varchar(50) in `timetables`, and
admin/Timetable.php performed **no clash validation whatsoever** — verified by
grepping the controller for clash/overlap/conflict/exists during Protocol Step 1.

That means the legacy system could silently:
  * book one teacher into two rooms at the same time,
  * book two lessons into one room at the same time,
  * give a class-section two simultaneous lessons.

All three are detected here. This is a deliberate departure from legacy
behaviour, recorded as an Improve decision — not blind parity.

BR-ACAD-012  A slot must end after it starts.
BR-ACAD-013  A teacher cannot be in two places at once.
BR-ACAD-014  A class-section cannot have two lessons at once.
BR-ACAD-015  A room cannot host two lessons at once (blank room = not tracked).
"""

from django.db.models import Q

from apps.academics.models import TimetableSlot


class TimetableClash(Exception):
    """A proposed slot collides with an existing one."""

    code = "timetable_clash"

    def __init__(self, kind, message, conflicting_slot=None):
        self.kind = kind
        self.message = message
        self.conflicting_slot = conflicting_slot
        super().__init__(message)


def _overlapping(day_of_week, start_time, end_time, exclude_pk=None):
    """
    Slots on the same day whose [start, end) interval intersects the candidate.

    Touching intervals do not clash: a lesson ending at 10:00 and one starting
    at 10:00 are fine.
    """
    queryset = TimetableSlot.objects.filter(
        day_of_week=day_of_week,
        start_time__lt=end_time,
        end_time__gt=start_time,
    ).select_related(
        "allocation",
        "allocation__teacher",
        "allocation__subject",
        "allocation__class_section",
        "allocation__class_section__class_level",
        "allocation__class_section__section",
    )
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)
    return queryset


def assert_no_clash(*, allocation, day_of_week, start_time, end_time, room="", exclude_pk=None):
    """
    Raise TimetableClash if the proposed slot conflicts. Returns None when clear.

    Only slots in the same academic year are considered — timetables from a past
    year are history, not a constraint.
    """
    if end_time <= start_time:
        raise TimetableClash(
            "invalid_range", "End time must be after the start time."
        )

    candidates = _overlapping(day_of_week, start_time, end_time, exclude_pk).filter(
        allocation__academic_year=allocation.academic_year
    )

    teacher_clash = candidates.filter(allocation__teacher=allocation.teacher).first()
    if teacher_clash:
        raise TimetableClash(
            "teacher_busy",
            f"{allocation.teacher.full_name} already teaches "
            f"{teacher_clash.allocation.subject.name} to "
            f"{teacher_clash.allocation.class_section} at that time.",
            teacher_clash,
        )

    section_clash = candidates.filter(
        allocation__class_section=allocation.class_section
    ).first()
    if section_clash:
        raise TimetableClash(
            "class_section_busy",
            f"{allocation.class_section} already has "
            f"{section_clash.allocation.subject.name} at that time.",
            section_clash,
        )

    if room:
        room_clash = candidates.filter(room__iexact=room).first()
        if room_clash:
            raise TimetableClash(
                "room_busy",
                f"Room {room} is already in use by "
                f"{room_clash.allocation.class_section} at that time.",
                room_clash,
            )


def teacher_week(teacher, academic_year):
    """Every slot a teacher is scheduled for, ordered for a weekly grid."""
    return (
        TimetableSlot.objects.filter(
            allocation__teacher=teacher,
            allocation__academic_year=academic_year,
        )
        .select_related(
            "allocation__subject",
            "allocation__class_section__class_level",
            "allocation__class_section__section",
        )
        .order_by("day_of_week", "start_time")
    )


def class_section_week(class_section, academic_year):
    """Every slot for a class-section, ordered for a weekly grid."""
    return (
        TimetableSlot.objects.filter(
            allocation__class_section=class_section,
            allocation__academic_year=academic_year,
        )
        .select_related("allocation__subject", "allocation__teacher")
        .order_by("day_of_week", "start_time")
    )
