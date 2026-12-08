"""
Attendance marking and reporting.

BR-ATT-002  One mark per learner per day; re-marking corrects, never duplicates.
BR-ATT-003  A register can only be taken for learners enrolled in that class.
BR-ATT-004  Marking the whole class a holiday is one action.
BR-ATT-005  Attendance rate excludes holidays.
BR-ATT-006  Newly-absent learners are reported so guardians can be notified.
BR-ATT-007  Registers cannot be taken for a future date.
BR-ATT-008  A teacher takes the register only of a class they teach that year
            (class teacher or subject teacher); the approve grant covers every
            class, so cover can be arranged.
"""

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.attendance.models import (
    AttendanceCode,
    AttendanceType,
    LearnerAttendance,
    StaffAttendance,
)
from apps.learners.models import Enrolment


class AttendanceError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def may_take_register(user, *, academic_year, class_section) -> bool:
    """BR-ATT-008. Whose register this is."""
    from apps.academics.models import ClassTeacher, SubjectAllocation

    if not user or not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser or user.has_module_action("attendance.learner", "approve"):
        return True
    return (
        ClassTeacher.objects.filter(
            teacher=user, academic_year=academic_year, class_section=class_section
        ).exists()
        or SubjectAllocation.objects.filter(
            teacher=user, academic_year=academic_year, class_section=class_section,
            is_active=True,
        ).exists()
    )


def _resolve_type(attendance_type_id=None, code=None):
    lookup = {"pk": attendance_type_id} if attendance_type_id else {"code": code}
    try:
        return AttendanceType.objects.get(is_active=True, **lookup)
    except AttendanceType.DoesNotExist as exc:
        raise AttendanceError(
            "unknown_attendance_type", "That attendance type does not exist."
        ) from exc


def class_register(*, academic_year, class_section, date):
    """
    The register sheet: every enrolled learner, with their existing mark if any.

    Mirrors the legacy LEFT JOIN in `Stuattendence_model::searchAttendenceClassSection`,
    but as ORM rather than a hand-built SQL string.
    """
    enrolments = (
        Enrolment.objects.filter(
            academic_year=academic_year,
            class_section=class_section,
            is_active=True,
            learner__is_active=True,
        )
        .select_related("learner")
        .order_by("roll_no", "learner__last_name", "learner__first_name")
    )

    existing = {
        mark.enrolment_id: mark
        for mark in LearnerAttendance.objects.filter(
            enrolment__in=enrolments, date=date
        ).select_related("attendance_type")
    }

    return [
        {"enrolment": enrolment, "mark": existing.get(enrolment.pk)}
        for enrolment in enrolments
    ]


@transaction.atomic
def mark_learner_register(*, academic_year, class_section, date, entries, user=None):
    """
    Save a whole class register in one call.

    `entries` is [{enrolment: <id>, attendance_type: <id>, remark: <str>}, ...].

    BR-ATT-002 (Improve). Legacy decided insert-vs-update from a hidden
    `attendendence_id` form field: 0 meant insert. If that field was stale or the
    form was submitted twice, a second row was written for the same learner and
    day — nothing in the schema prevented it. Here the (enrolment, date) pair is
    unique and this is an upsert.

    Returns a summary including `newly_absent` (BR-ATT-006).
    """
    if date > timezone.localdate():
        raise AttendanceError(
            "future_date", "A register cannot be taken for a future date."
        )

    # BR-ATT-003. The same learners the register sheet lists: a withdrawn
    # learner is not on it, so cannot be marked (or their guardians told).
    valid_enrolment_ids = set(
        Enrolment.objects.filter(
            academic_year=academic_year, class_section=class_section, is_active=True,
            learner__is_active=True,
        ).values_list("id", flat=True)
    )

    created, updated, newly_absent = 0, 0, []

    for entry in entries:
        enrolment_id = entry["enrolment"]
        # BR-ATT-003 — a mark must belong to this class's register.
        if enrolment_id not in valid_enrolment_ids:
            raise AttendanceError(
                "enrolment_not_in_class",
                "One or more learners are not enrolled in this class for this year.",
            )

        attendance_type = _resolve_type(attendance_type_id=entry["attendance_type"])

        existing = LearnerAttendance.objects.filter(
            enrolment_id=enrolment_id, date=date
        ).select_related("attendance_type").first()

        was_absent = bool(existing and existing.attendance_type.counts_as_absence)

        mark, was_created = LearnerAttendance.objects.update_or_create(
            enrolment_id=enrolment_id,
            date=date,
            defaults={
                "attendance_type": attendance_type,
                "remark": entry.get("remark", ""),
                "updated_by": user,
                **({"created_by": user} if existing is None else {}),
            },
        )

        if was_created:
            created += 1
        else:
            updated += 1

        # BR-ATT-006 (Improve). Legacy only collected absentees on the INSERT
        # branch, so correcting a learner from present to absent notified nobody.
        if attendance_type.counts_as_absence and not was_absent:
            newly_absent.append(mark.enrolment_id)

    # BR-ATT-006 said absentees are collected "so guardians can be notified".
    # Module 25 is the notifying. One notification per learner — a single
    # message naming every absentee would show each guardian the other
    # children's names.
    if newly_absent:
        from apps.messaging.services import notification_service

        absent_learners = [
            enrolment.learner
            for enrolment in Enrolment.objects.filter(
                pk__in=newly_absent
            ).select_related("learner")
        ]
        transaction.on_commit(
            lambda: notification_service.learners_absent(
                learners=absent_learners, on=date, user=user
            )
        )

    return {
        "created": created,
        "updated": updated,
        "newly_absent": newly_absent,
    }


@transaction.atomic
def mark_class_holiday(*, academic_year, class_section, date, remark="", user=None):
    """
    BR-ATT-004. Legacy did this by hardcoding `attendence_type_id = 5` in the
    controller — a magic number tied to a seed row. Here it resolves the type
    whose semantic code is `holiday`.
    """
    holiday = _resolve_type(code=AttendanceCode.HOLIDAY)
    enrolments = Enrolment.objects.filter(
        academic_year=academic_year, class_section=class_section, is_active=True,
        learner__is_active=True,
    )
    entries = [
        {"enrolment": e.pk, "attendance_type": holiday.pk, "remark": remark}
        for e in enrolments
    ]
    return mark_learner_register(
        academic_year=academic_year,
        class_section=class_section,
        date=date,
        entries=entries,
        user=user,
    )


@transaction.atomic
def mark_staff_register(*, date, entries, user=None):
    """Same upsert semantics for the staff register."""
    if date > timezone.localdate():
        raise AttendanceError(
            "future_date", "A register cannot be taken for a future date."
        )

    created, updated = 0, 0
    for entry in entries:
        attendance_type = _resolve_type(attendance_type_id=entry["attendance_type"])
        existing = StaffAttendance.objects.filter(
            staff_id=entry["staff"], date=date
        ).exists()

        StaffAttendance.objects.update_or_create(
            staff_id=entry["staff"],
            date=date,
            defaults={
                "attendance_type": attendance_type,
                "remark": entry.get("remark", ""),
                "updated_by": user,
                **({} if existing else {"created_by": user}),
            },
        )
        updated += 1 if existing else 0
        created += 0 if existing else 1

    return {"created": created, "updated": updated}


def learner_attendance_summary(*, enrolment, date_from=None, date_to=None):
    """
    Per-learner totals and attendance rate.

    BR-ATT-005: holidays are excluded from the denominator — a school closure is
    not a learner's absence. Legacy's `count_attendance_obj` simply counted rows
    per type with no notion of a rate at all.
    """
    marks = LearnerAttendance.objects.filter(enrolment=enrolment)
    if date_from:
        marks = marks.filter(date__gte=date_from)
    if date_to:
        marks = marks.filter(date__lte=date_to)

    totals = marks.values(
        "attendance_type__code", "attendance_type__name"
    ).annotate(count=Count("id"))

    counted = marks.filter(attendance_type__is_excluded_from_rate=False)
    counted_total = counted.count()
    present_like = counted.filter(attendance_type__counts_as_absence=False).count()

    return {
        "totals": [
            {
                "code": row["attendance_type__code"],
                "name": row["attendance_type__name"],
                "count": row["count"],
            }
            for row in totals
        ],
        "days_recorded": marks.count(),
        "days_counted": counted_total,
        "days_present": present_like,
        "attendance_rate": (
            round(present_like / counted_total * 100, 2) if counted_total else None
        ),
    }


def class_attendance_summary(*, academic_year, class_section, date_from, date_to):
    """Per-class daily rollup for the report screen."""
    marks = LearnerAttendance.objects.filter(
        enrolment__academic_year=academic_year,
        enrolment__class_section=class_section,
        date__gte=date_from,
        date__lte=date_to,
    )

    by_date = (
        marks.values("date")
        .annotate(
            total=Count("id"),
            absent=Count("id", filter=Q(attendance_type__counts_as_absence=True)),
            # BR-ATT-005. A holiday is neither present nor absent.
            holiday=Count("id", filter=Q(attendance_type__is_excluded_from_rate=True)),
        )
        .order_by("date")
    )

    return [
        {
            "date": row["date"],
            "total": row["total"],
            "absent": row["absent"],
            "holiday": row["holiday"],
            "present": row["total"] - row["absent"] - row["holiday"],
        }
        for row in by_date
    ]
