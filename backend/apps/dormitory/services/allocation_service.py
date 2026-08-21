"""
Putting a learner in a bed, and taking them out again.

Legacy had none of this. A learner's room was `students.hostel_room_id`, one
integer overwritten on every move, and the two capacity fields it validated on
input — `hostel.intake` and `hostel_rooms.no_of_bed` — were read by nothing.

BR-DRM-001  A room cannot hold more learners than it has beds.
BR-DRM-002  A learner has at most one current bed.
BR-DRM-003  A girls' hostel takes girls; a boys' hostel takes boys.
BR-DRM-004  Vacating records a date; it does not delete the allocation.
BR-DRM-005  Moving rooms vacates the old bed and allocates the new one, together.
BR-DRM-006  A hostel cannot hold more learners than its intake.
BR-DRM-007  The boarder roll is a permissioned report, narrowed for a teacher.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.core.fields import ZERO
from apps.dormitory.models import Hostel, HostelType, Room, RoomAllocation

QUANTUM = Decimal("0.0001")


class DormitoryError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _q(value) -> Decimal:
    return Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_UP)


def current_allocations(*, room=None, hostel=None, as_of=None):
    """
    Who is in a bed right now — or was, on a given date.

    "Current" is derived from the dates. There is no occupancy counter to drift
    out of step, and no flag to invert.
    """
    queryset = RoomAllocation.objects.filter(vacated_on__isnull=True)
    if as_of is not None:
        queryset = RoomAllocation.objects.filter(allocated_on__lte=as_of).filter(
            Q(vacated_on__isnull=True) | Q(vacated_on__gt=as_of)
        )
    if room is not None:
        queryset = queryset.filter(room=room)
    if hostel is not None:
        queryset = queryset.filter(room__hostel=hostel)
    return queryset


def beds_taken(room, *, as_of=None) -> int:
    """BR-DRM-001. Counted from the allocations, never stored."""
    return current_allocations(room=room, as_of=as_of).count()


def beds_free(room, *, as_of=None) -> int:
    return max(room.bed_count - beds_taken(room, as_of=as_of), 0)


def _check_gender(*, learner, hostel):
    """
    BR-DRM-003.

    ★ Legacy stored the hostel's type as `Girls`/`Boys`/`Combine` in a
    `varchar(50)` from a hardcoded PHP array, and **checked it against nothing**.
    """
    if hostel.hostel_type == HostelType.MIXED:
        return
    expected = "female" if hostel.hostel_type == HostelType.GIRLS else "male"
    if learner.gender != expected:
        raise DormitoryError(
            "hostel_type_mismatch",
            f"{hostel.name} is a {hostel.get_hostel_type_display().lower()} "
            f"hostel and {learner.full_name} is not.",
        )


@transaction.atomic
def allocate(
    *, learner, room, academic_year, allocated_on=None, note="", user=None
) -> RoomAllocation:
    """
    Put a learner in a bed.

    The room is locked while the beds are counted, so two wardens cannot both
    take the last one.
    """
    allocated_on = allocated_on or timezone.localdate()

    if not room.is_active:
        raise DormitoryError("room_inactive", f"{room.label} is not in use.")
    if not room.hostel.is_active:
        raise DormitoryError(
            "hostel_inactive", f"{room.hostel.name} is not in use."
        )

    _check_gender(learner=learner, hostel=room.hostel)

    # BR-DRM-002 — one bed at a time.
    existing = (
        RoomAllocation.objects.filter(learner=learner, vacated_on__isnull=True)
        .select_related("room__hostel")
        .first()
    )
    if existing is not None:
        raise DormitoryError(
            "learner_already_boarded",
            f"{learner.full_name} is already in {existing.room.label}. "
            "Transfer them rather than allocating a second bed.",
        )

    locked = Room.objects.select_for_update().get(pk=room.pk)
    if beds_taken(locked) >= locked.bed_count:
        raise DormitoryError(
            "room_full",
            f"{locked.label} has {locked.bed_count} bed(s) and they are taken.",
        )

    # BR-DRM-006 — the house limit, which legacy captured and never read.
    hostel = locked.hostel
    if hostel.intake > 0 and current_allocations(hostel=hostel).count() >= hostel.intake:
        raise DormitoryError(
            "hostel_full",
            f"{hostel.name} is at its intake of {hostel.intake}.",
        )

    return RoomAllocation.objects.create(
        learner=learner,
        room=locked,
        academic_year=academic_year,
        allocated_on=allocated_on,
        note=note,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def vacate(*, allocation, vacated_on=None, reason="", user=None) -> RoomAllocation:
    """
    BR-DRM-004. The learner leaves the bed; the record stays.

    Legacy overwrote `students.hostel_room_id`, so leaving a hostel and never
    having been in one looked identical.
    """
    if allocation.vacated_on is not None:
        raise DormitoryError(
            "already_vacated",
            f"That bed was already given up on {allocation.vacated_on}.",
        )

    vacated_on = vacated_on or timezone.localdate()
    if vacated_on < allocation.allocated_on:
        raise DormitoryError(
            "vacated_before_allocated",
            f"The bed was taken on {allocation.allocated_on}; it cannot be "
            f"given up on {vacated_on}.",
        )

    allocation.vacated_on = vacated_on
    allocation.vacate_reason = reason
    allocation.updated_by = user
    allocation.save(
        update_fields=["vacated_on", "vacate_reason", "updated_by", "updated_at"]
    )
    return allocation


@transaction.atomic
def transfer(
    *, learner, to_room, moved_on=None, reason="", note="", user=None
) -> RoomAllocation:
    """
    BR-DRM-005. Move a learner between beds in one transaction.

    Legacy did this by overwriting the column, which destroyed the fact that the
    learner had ever been in the old room.
    """
    moved_on = moved_on or timezone.localdate()

    current = (
        RoomAllocation.objects.filter(learner=learner, vacated_on__isnull=True)
        .select_related("room__hostel", "academic_year")
        .first()
    )
    if current is None:
        raise DormitoryError(
            "learner_not_boarded",
            f"{learner.full_name} is not in a room. Allocate one instead.",
        )
    if current.room_id == to_room.pk:
        raise DormitoryError(
            "same_room", f"{learner.full_name} is already in {to_room.label}."
        )

    academic_year = current.academic_year
    vacate(
        allocation=current,
        vacated_on=moved_on,
        reason=reason or f"Transferred to {to_room.label}",
        user=user,
    )
    return allocate(
        learner=learner,
        room=to_room,
        academic_year=academic_year,
        allocated_on=moved_on,
        note=note,
        user=user,
    )


# ------------------------------------------------------------------- reports


def occupancy(*, hostel=None, as_of=None, free_only=False):
    """
    How full each room is, and what the beds are worth.

    Legacy had no occupancy report at all — `no_of_bed` and `intake` were
    write-only, and `cost_per_bed float(10,2)` was money as a float that nothing
    ever read.
    """
    rooms = Room.objects.select_related("hostel", "room_type").filter(is_active=True)
    if hostel is not None:
        rooms = rooms.filter(hostel=hostel)

    rows = []
    total_beds = 0
    total_taken = 0
    expected_fees = ZERO
    for room in rooms:
        taken = beds_taken(room, as_of=as_of)
        free = max(room.bed_count - taken, 0)
        if free_only and free == 0:
            continue
        rows.append(
            {
                "room": room.pk,
                "hostel": room.hostel.name,
                "hostel_type": room.hostel.get_hostel_type_display(),
                "room_no": room.room_no,
                "room_type": room.room_type.name,
                "beds": room.bed_count,
                "taken": taken,
                "free": free,
                "is_full": free == 0,
                "boarding_fee": room.boarding_fee,
                "expected_fees": _q(room.boarding_fee * taken),
            }
        )
        total_beds += room.bed_count
        total_taken += taken
        expected_fees += _q(room.boarding_fee * taken)

    return {
        "as_of": as_of,
        "rows": rows,
        "total_beds": total_beds,
        "total_taken": total_taken,
        "total_free": max(total_beds - total_taken, 0),
        "expected_fees": expected_fees,
    }


def boarder_roll(*, hostel=None, class_section=None, as_of=None, class_ids=None):
    """
    ★ Who is boarding — the report this module exists to put behind a permission.

    Legacy's `studenthosteldetails()` and `printHostelReport()` are the only two
    methods in `admin/Hostelroom.php` without a `hasPrivilege` call, and they
    list every boarder's name, admission number, mobile number and **guardian's
    phone number**. The class-teacher narrowing in both is commented out while
    `$carray` is still built from every class.

    `class_ids` is that narrowing, restored and actually applied. The view
    supplies it for a teacher and omits it for a warden.
    """
    allocations = (
        current_allocations(hostel=hostel, as_of=as_of)
        .select_related("room__hostel", "room__room_type", "learner", "academic_year")
        .order_by("room__hostel__code", "room__room_no", "learner__last_name")
    )
    if class_ids is not None:
        allocations = allocations.filter(
            learner__enrolments__class_section_id__in=class_ids
        ).distinct()
    if class_section is not None:
        allocations = allocations.filter(
            learner__enrolments__class_section=class_section
        ).distinct()

    rows = []
    for allocation in allocations:
        learner = allocation.learner
        rows.append(
            {
                "allocation": allocation.pk,
                "learner": learner.pk,
                "admission_no": learner.admission_no,
                "name": learner.full_name,
                "gender": learner.get_gender_display(),
                "hostel": allocation.room.hostel.name,
                "room_no": allocation.room.room_no,
                "room_type": allocation.room.room_type.name,
                "allocated_on": allocation.allocated_on,
                "boarding_fee": allocation.room.boarding_fee,
            }
        )

    return {"as_of": as_of, "rows": rows, "total_boarders": len(rows)}


def learner_history(*, learner):
    """
    Every bed a learner has had.

    ★ Impossible in legacy: `students.hostel_room_id` held one room and was
    overwritten on every move.
    """
    allocations = (
        RoomAllocation.objects.filter(learner=learner)
        .select_related("room__hostel", "room__room_type", "academic_year")
        .order_by("allocated_on", "id")
    )
    return {
        "learner": {"id": learner.pk, "name": learner.full_name},
        "rows": [
            {
                "allocation": allocation.pk,
                "hostel": allocation.room.hostel.name,
                "room_no": allocation.room.room_no,
                "academic_year": allocation.academic_year.name,
                "allocated_on": allocation.allocated_on,
                "vacated_on": allocation.vacated_on,
                "vacate_reason": allocation.vacate_reason,
                "is_current": allocation.is_current,
            }
            for allocation in allocations
        ],
    }


def hostel_summary(*, as_of=None):
    """One line per house — beds, taken, free, against the intake."""
    rows = []
    for hostel in Hostel.objects.filter(is_active=True).annotate(
        room_count=Count("rooms", filter=Q(rooms__is_active=True))
    ):
        beds = sum(
            room.bed_count for room in hostel.rooms.filter(is_active=True)
        )
        taken = current_allocations(hostel=hostel, as_of=as_of).count()
        rows.append(
            {
                "hostel": hostel.pk,
                "code": hostel.code,
                "name": hostel.name,
                "hostel_type": hostel.get_hostel_type_display(),
                "rooms": hostel.room_count,
                "beds": beds,
                "taken": taken,
                "free": max(beds - taken, 0),
                "intake": hostel.intake,
                # Legacy captured `intake` on four controllers and read it never.
                "over_intake": hostel.intake > 0 and taken > hostel.intake,
            }
        )
    return {"as_of": as_of, "rows": rows}
