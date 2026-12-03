from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from threading import Barrier

import pytest
from django.core.management import call_command
from django.db import close_old_connections, connections

from apps.payroll.models import LeaveRequest, LeaveType
from apps.payroll.services import leave_service
from apps.payroll.services.payroll_service import PayrollError
from apps.staff.models import StaffProfile
from apps.staff.services import staff_service


@pytest.fixture
def concurrent_leave_data(transactional_db):
    # Another transactional test may have flushed the seeded number sequences.
    call_command("seed_foundation", verbosity=0)
    staff = staff_service.onboard_staff(first_name="Test", last_name="Employee", email="leave-test@example.com")
    leave_type = LeaveType.objects.create(code="TEST-LEAVE", name="Test leave", default_days_per_year=Decimal("9"))
    return staff, leave_type


@pytest.mark.django_db(transaction=True)
def test_concurrent_overlapping_requests_are_not_both_accepted(concurrent_leave_data):
    staff, leave_type = concurrent_leave_data
    barrier = Barrier(2)

    def request(_):
        close_old_connections()
        try:
            employee = StaffProfile.objects.get(pk=staff.pk)
            kind = LeaveType.objects.get(pk=leave_type.pk)
            barrier.wait(timeout=10)
            try:
                leave_service.request_leave(staff=employee, leave_type=kind, start_date=date(2030, 1, 7), end_date=date(2030, 1, 11))
                return "created"
            except PayrollError as exc:
                return exc.code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(request, range(2)))
    assert sorted(outcomes) == ["created", "overlapping_leave"]
    assert LeaveRequest.objects.filter(staff=staff).count() == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_approvals_cannot_exceed_entitlement(concurrent_leave_data):
    staff, leave_type = concurrent_leave_data
    first = leave_service.request_leave(staff=staff, leave_type=leave_type, start_date=date(2030, 1, 7), end_date=date(2030, 1, 11))
    second = leave_service.request_leave(staff=staff, leave_type=leave_type, start_date=date(2030, 1, 14), end_date=date(2030, 1, 18))
    barrier = Barrier(2)

    def approve(pk):
        close_old_connections()
        try:
            request = LeaveRequest.objects.get(pk=pk)
            barrier.wait(timeout=10)
            try:
                leave_service.decide(leave_request=request, approve=True)
                return "approved"
            except PayrollError as exc:
                return exc.code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(approve, [first.pk, second.pk]))
    assert sorted(outcomes) == ["approved", "exceeds_entitlement"]
    assert leave_service.balance(staff, leave_type, 2030)["remaining"] == Decimal("4")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("kind", ["individual", "default"])
def test_approval_and_entitlement_reduction_cannot_create_negative_balance(concurrent_leave_data, kind):
    from django.urls import reverse
    from rest_framework.test import APIClient
    from apps.accounts.models import Role, User

    staff, leave_type = concurrent_leave_data
    pending = leave_service.request_leave(staff=staff, leave_type=leave_type,
        start_date=date(2030, 1, 7), end_date=date(2030, 1, 11))
    user = User.objects.create_user(username=f"race-hr-{kind}", password="synthetic")
    user.roles.add(Role.objects.get(code="hr_officer"))
    barrier = Barrier(2)

    def approve():
        close_old_connections()
        try:
            request = LeaveRequest.objects.get(pk=pending.pk)
            barrier.wait(timeout=10)
            try:
                leave_service.decide(leave_request=request, approve=True)
                return "approved"
            except PayrollError as exc:
                return exc.code
        finally:
            connections.close_all()

    def reduce():
        close_old_connections()
        try:
            client = APIClient()
            client.force_authenticate(user=User.objects.get(pk=user.pk))
            barrier.wait(timeout=10)
            if kind == "individual":
                response = client.post(reverse("v1:payroll:leave-allocation-list"),
                    {"staff": staff.pk, "leave_type": leave_type.pk, "year": 2030, "days": "3.00"}, format="json")
            else:
                response = client.patch(reverse("v1:payroll:leave-type-detail", args=[leave_type.pk]),
                    {"default_days_per_year": "3.00"}, format="json")
            return "reduced" if response.status_code in (200, 201) else f"refused:{response.status_code}"
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        decision = pool.submit(approve)
        change = pool.submit(reduce)
        outcomes = (decision.result(timeout=20), change.result(timeout=20))
    assert outcomes in (("approved", "refused:400"), ("exceeds_entitlement", "reduced"))
    staff.refresh_from_db()
    leave_type.refresh_from_db()
    assert leave_service.balance(staff, leave_type, 2030)["remaining"] >= 0
