"""
Leave requests, entitlements and balances.

Legacy's leave module had three commented-out permission checks
(`Leaverequest::leaveRecord()`, `::addLeave()`, and `Payroll::create()`),
`leave_days int(11)` so no half-days, `status varchar(100)` free text, an
`applied_by varchar(200)` name string, and `alloted_leave varchar(100)` — an
entitlement stored as text.

BR-LVE-001  Days are decimal, so half-days work.
BR-LVE-002  A request cannot exceed the remaining entitlement.
BR-LVE-003  Requests for the same person cannot overlap.
BR-LVE-004  Only a pending request can be decided.
BR-LVE-005  The approver is recorded as a user, not a name string.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.fields import ZERO
from apps.payroll.models import (
    LeaveAllocation,
    LeaveRequest,
    LeaveStatus,
    LeaveType,
)
from apps.payroll.services.payroll_service import PayrollError
from apps.staff.models import StaffProfile


def working_days_between(start_date, end_date) -> Decimal:
    """
    Weekdays in a range, inclusive.

    The default when a caller does not specify — a five-day request across a
    weekend is three days of leave, not five.
    """
    days = 0
    current = start_date
    while current <= end_date:
        if current.weekday() < 5:
            days += 1
        current += timedelta(days=1)
    return Decimal(days)


#: Leave is counted in days to two places — half-days, not fractions of a cent.
DAY_QUANTUM = Decimal("0.01")


def _days(value) -> Decimal:
    return Decimal(value).quantize(DAY_QUANTUM)


def entitlement(staff, leave_type, year) -> Decimal:
    allocation = LeaveAllocation.objects.filter(
        staff=staff, leave_type=leave_type, year=year
    ).first()
    if allocation:
        return _days(allocation.days)
    return _days(leave_type.default_days_per_year)


def taken(staff, leave_type, year) -> Decimal:
    """Approved days in the year. Pending requests do not consume entitlement."""
    total = (
        LeaveRequest.objects.filter(
            staff=staff,
            leave_type=leave_type,
            status=LeaveStatus.APPROVED,
            start_date__year=year,
        ).aggregate(t=Sum("days"))["t"]
        or ZERO
    )
    return _days(total)


def balance(staff, leave_type, year) -> dict:
    allowed = entitlement(staff, leave_type, year)
    used = taken(staff, leave_type, year)
    return {
        "leave_type": leave_type.code,
        "name": leave_type.name,
        "is_paid": leave_type.is_paid,
        "entitlement": allowed,
        "taken": used,
        "remaining": _days(allowed - used),
    }


def balances(staff, year) -> list:
    from apps.payroll.models import LeaveType

    return [
        balance(staff, leave_type, year)
        for leave_type in LeaveType.objects.filter(is_active=True).order_by("code")
    ]


@transaction.atomic
def request_leave(
    *, staff, leave_type, start_date, end_date, days=None, reason="", user=None
) -> LeaveRequest:
    if end_date < start_date:
        raise PayrollError("dates_reversed", "Leave ends before it starts.")
    if end_date.year != start_date.year:
        raise PayrollError("leave_crosses_year", "Submit separate requests for each calendar year so entitlement is charged to the correct year.")

    days = Decimal(days) if days is not None else working_days_between(start_date, end_date)
    if days <= ZERO:
        raise PayrollError(
            "no_working_days", "That range contains no working days."
        )
    if days < Decimal("0.5"):
        raise PayrollError("invalid_days", "A leave request must be for at least half a day.")

    # Serialize requests and decisions for this employee, including requests
    # of different leave types whose dates may overlap.
    staff = StaffProfile.all_objects.select_for_update().get(pk=staff.pk)
    leave_type = LeaveType.objects.select_for_update().get(pk=leave_type.pk)
    if not staff.is_active or staff.deleted_at is not None:
        raise PayrollError("staff_inactive", "Leave cannot be requested for inactive staff.")
    if not leave_type.is_active:
        raise PayrollError("leave_type_inactive", "This leave type is not active.")

    # BR-LVE-003. Legacy allowed a person to be on two kinds of leave at once,
    # which made any balance meaningless.
    overlapping = LeaveRequest.objects.filter(
        staff=staff,
        status__in=(LeaveStatus.PENDING, LeaveStatus.APPROVED),
        start_date__lte=end_date,
        end_date__gte=start_date,
    ).first()
    if overlapping:
        raise PayrollError(
            "overlapping_leave",
            f"{staff.full_name} already has leave from {overlapping.start_date} "
            f"to {overlapping.end_date}.",
        )

    # BR-LVE-002 — checked against the *approved* balance, so two pending
    # requests can both be submitted and the approver decides.
    remaining = balance(staff, leave_type, start_date.year)["remaining"]
    if days > remaining:
        raise PayrollError(
            "exceeds_entitlement",
            f"{days} days requested but only {remaining} of {leave_type.name} remain.",
        )

    return LeaveRequest.objects.create(
        staff=staff,
        leave_type=leave_type,
        start_date=start_date,
        end_date=end_date,
        days=days,
        reason=reason,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def decide(*, leave_request, approve, note="", user=None) -> LeaveRequest:
    """
    BR-LVE-004/005. The decision and the decider are both recorded — legacy kept
    `applied_by varchar(200)` and nothing at all about who approved.
    """
    staff = StaffProfile.all_objects.select_for_update().get(pk=leave_request.staff_id)
    leave_request = LeaveRequest.objects.select_for_update().select_related("staff", "leave_type").get(pk=leave_request.pk)
    LeaveType.objects.select_for_update().get(pk=leave_request.leave_type_id)
    if leave_request.status != LeaveStatus.PENDING:
        raise PayrollError(
            "already_decided",
            f"That request is already {leave_request.get_status_display().lower()}.",
        )

    if approve:
        if not staff.is_active or staff.deleted_at is not None:
            raise PayrollError("staff_inactive", "Leave cannot be approved for inactive staff.")
        remaining = balance(
            leave_request.staff, leave_request.leave_type, leave_request.start_date.year
        )["remaining"]
        if leave_request.days > remaining:
            raise PayrollError(
                "exceeds_entitlement",
                f"Approving this would exceed the entitlement by "
                f"{leave_request.days - remaining} days.",
            )

    leave_request.status = LeaveStatus.APPROVED if approve else LeaveStatus.REJECTED
    leave_request.decided_at = timezone.now()
    leave_request.decided_by = user
    leave_request.decision_note = note
    leave_request.updated_by = user
    leave_request.save(
        update_fields=[
            "status", "decided_at", "decided_by", "decision_note",
            "updated_by", "updated_at",
        ]
    )
    return leave_request


@transaction.atomic
def cancel(*, leave_request, user=None) -> LeaveRequest:
    """
    Cancel a request. Refused once the leave has started — cancelling leave
    somebody has already taken would silently restore entitlement they used.
    """
    StaffProfile.all_objects.select_for_update().get(pk=leave_request.staff_id)
    leave_request = LeaveRequest.objects.select_for_update().get(pk=leave_request.pk)
    if leave_request.status == LeaveStatus.CANCELLED:
        return leave_request
    if leave_request.status == LeaveStatus.REJECTED:
        raise PayrollError(
            "already_decided", "A rejected request cannot be cancelled."
        )
    if leave_request.start_date <= timezone.localdate():
        raise PayrollError(
            "leave_started",
            "That leave has already started and cannot be cancelled.",
        )

    leave_request.status = LeaveStatus.CANCELLED
    leave_request.updated_by = user
    leave_request.save(update_fields=["status", "updated_by", "updated_at"])
    return leave_request
