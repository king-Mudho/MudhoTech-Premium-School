"""
Functional parity — HR & Payroll.

The most defective module in the audit, and one defect is in a different class
from everything else: **the payslip was never calculated**.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.payroll.models import (
    LeaveRequest,
    Payslip,
    SalaryStructure,
)
from apps.payroll.services import leave_service, payroll_service

pytestmark = pytest.mark.django_db


# ------------------------------------------------- ★ the calculation itself


def test_parity_net_pay_is_never_supplied_by_a_caller(teacher, structure, run):
    """
    ★ **Deprecate** MKS — the worst defect found anywhere in this system.

    `Payroll::payslip()`:

        $basic           = $this->input->post("basic");
        $total_allowance = $this->input->post("total_allowance");
        $total_deduction = $this->input->post("total_deduction");
        $net_salary      = $this->input->post("net_salary");
        $tax             = $this->input->post("tax");

    `net_salary` appears three times in the whole controller — read from POST,
    validated as `trim|required`, written to the database. The arithmetic lived
    in the browser, so anyone who could reach the endpoint could pay themselves
    any amount, and no recomputation would ever have detected it.

    `generate_payslip` takes only *who* and *which run*. There is no parameter
    through which a figure could be passed.
    """
    import inspect

    signature = inspect.signature(payroll_service.generate_payslip)
    assert set(signature.parameters) == {"run", "staff", "user"}

    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    assert payslip.net_pay == Decimal("1040.0000")


def test_parity_the_totals_must_agree_with_the_lines(teacher, structure, run):
    """
    **Improve** on MKS. Legacy wrote the totals first and the allowance and
    deduction rows afterwards, in a loop, with no transaction and nothing
    reconciling the two. A check constraint enforces the relationship here.
    """
    from django.db import IntegrityError, transaction

    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    assert (
        payslip.net_pay
        == payslip.gross_earnings - payslip.total_deductions - payslip.leave_deduction
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        Payslip.objects.filter(pk=payslip.pk).update(gross_earnings=Decimal("1"))


def test_parity_payroll_money_is_decimal_not_int():
    """
    ★ **Deprecate** MKS. `staff_payroll.basic_salary int(11)` and every money
    column of `staff_payslip` — `basic`, `total_allowance`, `total_deduction`,
    `leave_deduction`, `net_salary` — are `int(11)`. **Payroll could not express
    a cent.** `tax` was `varchar(200)`.
    """
    for field_name in (
        "basic", "gross_earnings", "total_deductions", "leave_deduction", "net_pay"
    ):
        field = Payslip._meta.get_field(field_name)
        assert field.get_internal_type() == "DecimalField"
        assert (field.max_digits, field.decimal_places) == (18, 4)

    field = SalaryStructure._meta.get_field("basic_salary")
    assert (field.max_digits, field.decimal_places) == (18, 4)


def test_parity_leave_is_actually_deducted(teacher, structure, run, unpaid_leave):
    """
    ★ **Deprecate** MKS. `'leave_deduction' => '0'` was hardcoded in the insert.
    The form posted a value into `$leave_deduction`, which was then never used,
    and `create()` counted leave days that nothing consumed.
    """
    request = leave_service.request_leave(
        staff=teacher, leave_type=unpaid_leave,
        start_date=date(2026, 3, 9), end_date=date(2026, 3, 13),
    )
    leave_service.decide(leave_request=request, approve=True)

    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    assert payslip.leave_deduction > Decimal("0")
    assert payslip.net_pay < Decimal("1040.0000")


# ------------------------------------------------------------------- period


def test_parity_a_pay_period_is_a_date_range():
    """
    **Deprecate** MKS. `staff_payslip.month varchar(200)` and
    `year varchar(200)` — a period as two strings, so payslips could not be
    ordered or compared by period at all.
    """
    from apps.payroll.models import PayrollRun

    for field_name in ("period_start", "period_end"):
        assert PayrollRun._meta.get_field(field_name).get_internal_type() == "DateField"


def test_parity_a_pay_rise_does_not_rewrite_history(teacher, structure, run):
    """
    **Improve** on MKS, which kept one mutable `staff_payroll` row per employee.
    Changing the salary changed the basis of every payslip ever issued.
    """
    march = payroll_service.generate_payslip(run=run, staff=teacher)

    SalaryStructure.objects.create(
        staff=teacher, effective_from=date(2026, 6, 1), basic_salary=Decimal("5000")
    )
    march.refresh_from_db()
    assert march.basic == Decimal("1000.0000")


# ------------------------------------------------------------------- leave


def test_parity_leave_days_can_be_halves(teacher, annual_leave):
    """**Deprecate** MKS. `staff_leave_request.leave_days int(11)`."""
    request = leave_service.request_leave(
        staff=teacher, leave_type=annual_leave,
        start_date=date(2026, 3, 9), end_date=date(2026, 3, 9),
        days=Decimal("0.5"),
    )
    assert request.days == Decimal("0.50")


def test_parity_leave_status_is_a_constrained_choice():
    """**Deprecate** MKS. `staff_leave_request.status varchar(100)` free text."""
    field = LeaveRequest._meta.get_field("status")
    assert field.choices is not None
    assert {c[0] for c in field.choices} == {
        "pending", "approved", "rejected", "cancelled"
    }


def test_parity_the_applicant_and_approver_are_people(teacher, annual_leave, db, seeded):
    """
    **Deprecate** MKS. `applied_by varchar(200)` was a name string, and nothing
    at all recorded who approved a request.
    """
    from apps.accounts.models import User

    assert LeaveRequest._meta.get_field("staff").many_to_one
    assert LeaveRequest._meta.get_field("decided_by").many_to_one

    approver = User.objects.create_user(username="head", password="x")
    request = leave_service.request_leave(
        staff=teacher, leave_type=annual_leave,
        start_date=date(2026, 3, 9), end_date=date(2026, 3, 13),
    )
    leave_service.decide(leave_request=request, approve=True, user=approver)
    request.refresh_from_db()
    assert request.decided_by_id == approver.pk


def test_parity_an_entitlement_is_a_number(teacher, annual_leave):
    """**Deprecate** MKS. `staff_leave_details.alloted_leave varchar(100)`."""
    from apps.payroll.models import LeaveAllocation

    field = LeaveAllocation._meta.get_field("days")
    assert field.get_internal_type() == "DecimalField"


def test_parity_a_leave_type_flag_is_a_boolean():
    """**Deprecate** MKS. `leave_types.is_active varchar(50)`."""
    from apps.payroll.models import LeaveType

    assert LeaveType._meta.get_field("is_active").get_internal_type() == "BooleanField"


# -------------------------------------------------------------- permissions


def test_parity_payroll_is_authorised(seeded):
    """
    ★ **Deprecate** MKS. **Three permission checks are commented out** in this
    area — `Payroll::create()`, `Leaverequest::leaveRecord()` and
    `Leaverequest::addLeave()`. Generating payroll was unauthorised.
    `payslipView()` also gated on `staff`, not `staff_payroll`.
    """
    from apps.accounts.models import PermissionModule, Role

    for code in (
        "payroll.component",
        "payroll.salary_structure",
        "payroll.run",
        "payroll.payslip",
        "payroll.leave",
        "payroll.leave_type",
    ):
        assert PermissionModule.objects.filter(code=code, is_active=True).exists()

    teacher_role = Role.objects.get(code="teacher")
    assert not teacher_role.permissions.filter(
        module__code__startswith="payroll."
    ).exists()


def test_parity_preparing_and_authorising_pay_are_separate(seeded):
    """
    **Improve** on MKS, which had no approval step at all — a payslip existed the
    moment the form was submitted, and there was nothing to approve.

    HR prepares a run; finance authorises and pays it.
    """
    from apps.accounts.models import Role

    hr = Role.objects.get(code="hr_officer")
    accountant = Role.objects.get(code="accountant")

    assert hr.permissions.filter(module__code="payroll.run", can_add=True).exists()
    assert not hr.permissions.filter(
        module__code="payroll.run", can_approve=True
    ).exists()
    assert accountant.permissions.filter(
        module__code="payroll.run", can_approve=True
    ).exists()


# ------------------------------------------------------------------ ledger


def test_parity_payroll_posts_to_the_ledger(teacher, structure, run, chart, period):
    """**Improve** on MKS, which posted nothing."""
    from apps.finance.services import ledger_service

    payroll_service.generate_payslip(run=run, staff=teacher)
    payroll_service.approve_run(run=run)

    run.refresh_from_db()
    assert run.journal_entry is not None and run.journal_entry.is_balanced
    assert ledger_service.trial_balance()["balanced"]


def test_parity_a_payslip_is_never_hard_deleted(teacher, structure, run):
    """A payslip is a statutory record."""
    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    payslip.delete()
    assert Payslip.all_objects.filter(pk=payslip.pk).exists()
