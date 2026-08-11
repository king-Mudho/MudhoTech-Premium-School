"""Leave requests, entitlements and balances."""

from datetime import date
from decimal import Decimal

import pytest

from apps.payroll.models import LeaveAllocation, LeaveStatus
from apps.payroll.services import leave_service
from apps.payroll.services.payroll_service import PayrollError

pytestmark = pytest.mark.django_db


def test_days_default_to_working_days(teacher, annual_leave):
    """
    A Monday-to-Friday-plus-weekend request is five days of leave, not seven.
    Legacy stored whatever `leave_days int(11)` was posted.
    """
    request = leave_service.request_leave(
        staff=teacher,
        leave_type=annual_leave,
        start_date=date(2026, 3, 9),   # Monday
        end_date=date(2026, 3, 15),    # Sunday
    )
    assert request.days == Decimal("5.00")


def test_half_days_work(teacher, annual_leave):
    """BR-LVE-001. Legacy's `leave_days int(11)` could not express a half-day."""
    request = leave_service.request_leave(
        staff=teacher,
        leave_type=annual_leave,
        start_date=date(2026, 3, 9),
        end_date=date(2026, 3, 9),
        days=Decimal("0.5"),
    )
    assert request.days == Decimal("0.50")


def test_a_request_cannot_exceed_the_entitlement(teacher, annual_leave):
    """BR-LVE-002."""
    with pytest.raises(PayrollError) as exc:
        leave_service.request_leave(
            staff=teacher,
            leave_type=annual_leave,
            start_date=date(2026, 3, 2),
            end_date=date(2026, 5, 29),  # far more than 22 days
        )
    assert exc.value.code == "exceeds_entitlement"


def test_an_explicit_allocation_overrides_the_default(teacher, annual_leave):
    LeaveAllocation.objects.create(
        staff=teacher, leave_type=annual_leave, year=2026, days=Decimal("5")
    )
    with pytest.raises(PayrollError) as exc:
        leave_service.request_leave(
            staff=teacher,
            leave_type=annual_leave,
            start_date=date(2026, 3, 9),
            end_date=date(2026, 3, 20),  # 10 working days
        )
    assert exc.value.code == "exceeds_entitlement"


def test_overlapping_requests_are_refused(teacher, annual_leave, unpaid_leave):
    """
    BR-LVE-003. Legacy let a person be on two kinds of leave at once, which made
    any balance meaningless.
    """
    leave_service.request_leave(
        staff=teacher,
        leave_type=annual_leave,
        start_date=date(2026, 3, 9),
        end_date=date(2026, 3, 13),
    )
    with pytest.raises(PayrollError) as exc:
        leave_service.request_leave(
            staff=teacher,
            leave_type=unpaid_leave,
            start_date=date(2026, 3, 11),
            end_date=date(2026, 3, 17),
        )
    assert exc.value.code == "overlapping_leave"


def test_reversed_dates_are_refused(teacher, annual_leave):
    with pytest.raises(PayrollError) as exc:
        leave_service.request_leave(
            staff=teacher,
            leave_type=annual_leave,
            start_date=date(2026, 3, 13),
            end_date=date(2026, 3, 9),
        )
    assert exc.value.code == "dates_reversed"


def test_a_weekend_only_request_is_refused(teacher, annual_leave):
    with pytest.raises(PayrollError) as exc:
        leave_service.request_leave(
            staff=teacher,
            leave_type=annual_leave,
            start_date=date(2026, 3, 14),  # Saturday
            end_date=date(2026, 3, 15),    # Sunday
        )
    assert exc.value.code == "no_working_days"


# ------------------------------------------------------------------ deciding


def test_approving_consumes_the_balance(teacher, annual_leave):
    request = leave_service.request_leave(
        staff=teacher, leave_type=annual_leave,
        start_date=date(2026, 3, 9), end_date=date(2026, 3, 13),
    )
    assert leave_service.balance(teacher, annual_leave, 2026)["remaining"] == Decimal("22")

    leave_service.decide(leave_request=request, approve=True)
    assert leave_service.balance(teacher, annual_leave, 2026)["remaining"] == Decimal("17")


def test_a_pending_request_does_not_consume_the_balance(teacher, annual_leave):
    """So two requests can be submitted and the approver decides between them."""
    leave_service.request_leave(
        staff=teacher, leave_type=annual_leave,
        start_date=date(2026, 3, 9), end_date=date(2026, 3, 13),
    )
    assert leave_service.balance(teacher, annual_leave, 2026)["taken"] == Decimal("0")


def test_rejecting_leaves_the_balance_alone(teacher, annual_leave):
    request = leave_service.request_leave(
        staff=teacher, leave_type=annual_leave,
        start_date=date(2026, 3, 9), end_date=date(2026, 3, 13),
    )
    leave_service.decide(leave_request=request, approve=False, note="Exam week")
    request.refresh_from_db()
    assert request.status == LeaveStatus.REJECTED
    assert request.decision_note == "Exam week"
    assert leave_service.balance(teacher, annual_leave, 2026)["remaining"] == Decimal("22")


def test_a_decided_request_cannot_be_decided_again(teacher, annual_leave):
    """BR-LVE-004."""
    request = leave_service.request_leave(
        staff=teacher, leave_type=annual_leave,
        start_date=date(2026, 3, 9), end_date=date(2026, 3, 13),
    )
    leave_service.decide(leave_request=request, approve=True)
    with pytest.raises(PayrollError) as exc:
        leave_service.decide(leave_request=request, approve=False)
    assert exc.value.code == "already_decided"


def test_the_approver_is_recorded_as_a_user(teacher, annual_leave, db, seeded):
    """
    BR-LVE-005. Legacy stored `applied_by varchar(200)` — a name string — and
    nothing at all about who approved.
    """
    from apps.accounts.models import User

    approver = User.objects.create_user(username="head", password="x")
    request = leave_service.request_leave(
        staff=teacher, leave_type=annual_leave,
        start_date=date(2026, 3, 9), end_date=date(2026, 3, 13),
    )
    leave_service.decide(leave_request=request, approve=True, user=approver)
    request.refresh_from_db()
    assert request.decided_by_id == approver.pk
    assert request.decided_at is not None


def test_future_leave_can_be_cancelled(teacher, annual_leave):
    request = leave_service.request_leave(
        staff=teacher, leave_type=annual_leave,
        start_date=date(2099, 3, 9), end_date=date(2099, 3, 13),
    )
    leave_service.cancel(leave_request=request)
    request.refresh_from_db()
    assert request.status == LeaveStatus.CANCELLED


def test_started_leave_cannot_be_cancelled(teacher, annual_leave):
    """Cancelling leave already taken would restore entitlement that was used."""
    request = leave_service.request_leave(
        staff=teacher, leave_type=annual_leave,
        start_date=date(2020, 3, 9), end_date=date(2020, 3, 13),
    )
    with pytest.raises(PayrollError) as exc:
        leave_service.cancel(leave_request=request)
    assert exc.value.code == "leave_started"


def test_balances_cover_every_active_type(teacher, annual_leave, unpaid_leave):
    result = leave_service.balances(teacher, 2026)
    assert {row["leave_type"] for row in result} == {"ANN", "UNP"}
    assert all(row["remaining"] == row["entitlement"] for row in result)
