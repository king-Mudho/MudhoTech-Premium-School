"""
Payroll calculation.

The first test is the one that matters: legacy never calculated a payslip.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.payroll.models import (
    Payslip,
    PayrollRunStatus,
    SalaryStructure,
    SalaryStructureLine,
)
from apps.payroll.services import leave_service, payroll_service
from apps.payroll.services.payroll_service import PayrollError

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------ ★ calculation


def test_net_pay_is_computed_from_the_structure(teacher, structure, run):
    """
    ★ **The defect this module exists to fix.**

    `Payroll::payslip()` did `$net_salary = $this->input->post("net_salary");`
    and stored it. `net_salary` appears three times in the whole controller —
    read from POST, validated as `required`, written. The server never computed
    or checked it, so anyone reaching the endpoint could pay themselves anything.

    Basic 1,000 + housing 200 + transport 10% of basic (100) = gross 1,300.
    PAYE 20% of gross = 260. Net 1,040.
    """
    payslip = payroll_service.generate_payslip(run=run, staff=teacher)

    assert payslip.basic == Decimal("1000.0000")
    assert payslip.gross_earnings == Decimal("1300.0000")
    assert payslip.total_deductions == Decimal("260.0000")
    assert payslip.net_pay == Decimal("1040.0000")


def test_the_lines_explain_the_totals(teacher, structure, run):
    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    earnings = payslip.lines.filter(kind="earning")
    deductions = payslip.lines.filter(kind="deduction")

    assert sum(line.amount for line in earnings) == Decimal("300.0000")  # + basic
    assert payslip.basic + sum(line.amount for line in earnings) == payslip.gross_earnings
    assert sum(line.amount for line in deductions) == payslip.total_deductions


def test_a_percentage_line_records_the_rate_applied(teacher, structure, run):
    """So the figure can be re-derived rather than merely believed."""
    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    paye = payslip.lines.get(component__code="PAYE")
    assert paye.percent_applied == Decimal("20.0000")
    assert paye.amount == Decimal("260.0000")


def test_percent_of_gross_resolves_after_the_earnings(
    teacher, structure, run, pension
):
    """
    BR-PAY-006. Pension is 5% of basic (50); PAYE is 20% of gross. If PAYE
    resolved first it would see a different gross and give a different answer,
    so the order is fixed rather than incidental.
    """
    SalaryStructureLine.objects.create(
        structure=structure, component=pension, percent=Decimal("5")
    )
    payslip = payroll_service.generate_payslip(run=run, staff=teacher)

    assert payslip.gross_earnings == Decimal("1300.0000")
    assert payslip.lines.get(component__code="PENS").amount == Decimal("50.0000")
    assert payslip.lines.get(component__code="PAYE").amount == Decimal("260.0000")
    assert payslip.total_deductions == Decimal("310.0000")
    assert payslip.net_pay == Decimal("990.0000")


def test_payroll_has_cents(teacher, housing, run):
    """
    ★ **Deprecate** MKS. `staff_payroll.basic_salary` and every money column of
    `staff_payslip` are `int(11)` — payroll could not express a cent.
    """
    SalaryStructure.objects.create(
        staff=teacher, effective_from=date(2026, 1, 1), basic_salary=Decimal("1234.56")
    )
    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    assert payslip.basic == Decimal("1234.5600")
    assert payslip.net_pay == Decimal("1234.5600")


def test_the_database_refuses_a_payslip_whose_net_disagrees(teacher, structure, run):
    """
    BR-PAY-003. A check constraint, not a convention — because legacy's totals
    and lines were written separately and nothing reconciled them.
    """
    from django.db import IntegrityError, transaction

    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    with pytest.raises(IntegrityError), transaction.atomic():
        Payslip.objects.filter(pk=payslip.pk).update(net_pay=Decimal("99999"))


def test_a_percentage_above_a_hundred_is_refused_by_the_database(teacher, paye):
    """A rate over 100% is nonsense, and the constraint says so."""
    from django.db import IntegrityError, transaction

    structure = SalaryStructure.objects.create(
        staff=teacher, effective_from=date(2026, 1, 1), basic_salary=Decimal("1000")
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        SalaryStructureLine.objects.create(
            structure=structure, component=paye, percent=Decimal("150")
        )


def test_deductions_exceeding_gross_are_refused(teacher, run, chart):
    """
    BR-PAY-007. Legacy would have stored a negative net without comment, because
    it stored whatever the browser sent.
    """
    from apps.payroll.models import SalaryComponent

    garnishee = SalaryComponent.objects.create(
        code="GARN", name="Garnishee order", kind="deduction", basis="fixed",
        sequence=95, account=chart["2200"],
    )
    structure = SalaryStructure.objects.create(
        staff=teacher, effective_from=date(2026, 1, 1), basic_salary=Decimal("1000")
    )
    SalaryStructureLine.objects.create(
        structure=structure, component=garnishee, amount=Decimal("5000")
    )
    with pytest.raises(PayrollError) as exc:
        payroll_service.generate_payslip(run=run, staff=teacher)
    assert exc.value.code == "net_pay_negative"


def test_an_inactive_component_is_skipped(teacher, structure, run, housing):
    housing.is_active = False
    housing.save()
    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    assert payslip.gross_earnings == Decimal("1100.0000")


# ----------------------------------------------------------------- structure


def test_the_structure_in_force_on_the_pay_date_is_used(teacher, structure, run):
    """
    BR-PAY-008. Legacy kept one mutable `staff_payroll` row, so a pay rise
    rewrote every past payslip's basis.
    """
    SalaryStructure.objects.create(
        staff=teacher, effective_from=date(2026, 6, 1), basic_salary=Decimal("2000")
    )
    # The March run must still use the January structure.
    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    assert payslip.basic == Decimal("1000.0000")
    assert payslip.structure_id == structure.pk


def test_a_staff_member_with_no_structure_is_refused(clerk, run):
    with pytest.raises(PayrollError) as exc:
        payroll_service.generate_payslip(run=run, staff=clerk)
    assert exc.value.code == "no_salary_structure"


def test_generating_a_run_reports_who_was_skipped_and_why(
    teacher, clerk, structure, run
):
    """
    A missing structure is an administrative gap somebody must close, not a
    person to leave unpaid without comment.
    """
    from apps.staff.models import StaffProfile

    result = payroll_service.generate_run(
        run=run, staff_queryset=StaffProfile.objects.all()
    )
    assert len(result["generated"]) == 1
    assert len(result["skipped"]) == 1
    assert result["skipped"][0]["reason"] == "no_salary_structure"


# --------------------------------------------------------------------- leave


def test_unpaid_leave_is_actually_deducted(teacher, structure, run, unpaid_leave):
    """
    ★ **Deprecate** MKS. `'leave_deduction' => '0'` was hardcoded in the insert.
    The form posted a value into `$leave_deduction`, which was then never used,
    and `create()` counted leave days that nothing consumed.

    March 2026 has 22 weekdays. Gross 1,300 ÷ 22 = 59.0909 a day; 5 unpaid days
    is 295.4545.
    """
    leave = leave_service.request_leave(
        staff=teacher,
        leave_type=unpaid_leave,
        start_date=date(2026, 3, 9),
        end_date=date(2026, 3, 13),
    )
    leave_service.decide(leave_request=leave, approve=True)

    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    assert payslip.unpaid_leave_days == Decimal("5.00")
    assert payslip.working_days == 22
    assert payslip.leave_deduction == Decimal("295.4545")
    assert payslip.net_pay == Decimal("744.5455")


def test_paid_leave_is_not_deducted(teacher, structure, run, annual_leave):
    leave = leave_service.request_leave(
        staff=teacher,
        leave_type=annual_leave,
        start_date=date(2026, 3, 9),
        end_date=date(2026, 3, 13),
    )
    leave_service.decide(leave_request=leave, approve=True)

    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    assert payslip.leave_deduction == Decimal("0.0000")
    assert payslip.net_pay == Decimal("1040.0000")


def test_a_pending_unpaid_request_does_not_deduct(teacher, structure, run, unpaid_leave):
    leave_service.request_leave(
        staff=teacher,
        leave_type=unpaid_leave,
        start_date=date(2026, 3, 9),
        end_date=date(2026, 3, 13),
    )
    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    assert payslip.leave_deduction == Decimal("0.0000")


# ----------------------------------------------------------------- the run


def test_one_payslip_per_employee_per_period(teacher, structure, run):
    payroll_service.generate_payslip(run=run, staff=teacher)
    with pytest.raises(PayrollError) as exc:
        payroll_service.generate_payslip(run=run, staff=teacher)
    assert exc.value.code == "payslip_exists"


def test_two_runs_cannot_cover_the_same_period(run):
    with pytest.raises(PayrollError) as exc:
        payroll_service.create_run(
            period_start=date(2026, 3, 1), period_end=date(2026, 3, 31)
        )
    assert exc.value.code == "run_exists"


def test_an_approved_run_cannot_be_changed(teacher, structure, run, chart, period):
    payroll_service.generate_payslip(run=run, staff=teacher)
    payroll_service.approve_run(run=run)

    run.refresh_from_db()
    assert run.status == PayrollRunStatus.APPROVED
    with pytest.raises(PayrollError) as exc:
        payroll_service.generate_payslip(run=run, staff=teacher)
    assert exc.value.code == "run_not_draft"


def test_an_empty_run_cannot_be_approved(run, chart, period):
    with pytest.raises(PayrollError) as exc:
        payroll_service.approve_run(run=run)
    assert exc.value.code == "run_is_empty"


# ---------------------------------------------------------------- the ledger


def test_approving_posts_the_cost(teacher, structure, run, chart, period):
    """
    Dr Salaries 1,300; Cr Payroll liabilities 260 (PAYE) + 1,040 (net).
    Legacy posted nothing at all.
    """
    from apps.finance.services import ledger_service

    payroll_service.generate_payslip(run=run, staff=teacher)
    payroll_service.approve_run(run=run)

    run.refresh_from_db()
    entry = run.journal_entry
    assert entry is not None and entry.is_balanced
    assert entry.lines.get(account=chart["5200"]).debit == Decimal("1300.0000")
    assert ledger_service.account_balance(chart["2200"])["balance"] == Decimal("1300.0000")
    assert ledger_service.trial_balance()["balanced"]


def test_paying_clears_the_liability(teacher, structure, run, chart, period):
    from apps.finance.services import ledger_service

    payroll_service.generate_payslip(run=run, staff=teacher)
    payroll_service.approve_run(run=run)
    payroll_service.mark_paid(run=run, paid_on=date(2026, 3, 31))

    run.refresh_from_db()
    assert run.status == PayrollRunStatus.PAID
    # PAYE is still owed to the revenue authority; only the net has been paid.
    assert ledger_service.account_balance(chart["2200"])["balance"] == Decimal("260.0000")
    assert ledger_service.trial_balance()["balanced"]


def test_a_run_cannot_be_paid_before_approval(teacher, structure, run, chart, period):
    """Approving payroll and releasing the money are different acts."""
    payroll_service.generate_payslip(run=run, staff=teacher)
    with pytest.raises(PayrollError) as exc:
        payroll_service.mark_paid(run=run)
    assert exc.value.code == "run_not_approved"


def test_unpaid_leave_is_not_an_expense(teacher, structure, run, unpaid_leave, chart, period):
    """The school's cost is what was worked, not what would have been earned."""
    leave = leave_service.request_leave(
        staff=teacher, leave_type=unpaid_leave,
        start_date=date(2026, 3, 9), end_date=date(2026, 3, 13),
    )
    leave_service.decide(leave_request=leave, approve=True)
    payroll_service.generate_payslip(run=run, staff=teacher)
    payroll_service.approve_run(run=run)

    run.refresh_from_db()
    assert run.journal_entry.lines.get(account=chart["5200"]).debit == Decimal(
        "1004.5455"
    )  # 1300 gross less 295.4545 unpaid leave
    assert run.journal_entry.is_balanced


def test_a_payslip_is_soft_deleted(teacher, structure, run):
    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    payslip.delete()
    assert not Payslip.objects.filter(pk=payslip.pk).exists()
    assert Payslip.all_objects.filter(pk=payslip.pk).exists()


# ------------------------------------------------ audit 2026-12-04 (BR-PAY-011..013)


def test_unpaid_leave_across_two_pay_periods_is_split_between_them(teacher, structure, run, unpaid_leave):
    """
    BR-PAY-011. Monday 30 March to Friday 3 April is 5 unpaid days: 2 fall in
    March and 3 in April. Each payslip deducts only its own days.
    """
    leave = leave_service.request_leave(
        staff=teacher, leave_type=unpaid_leave,
        start_date=date(2026, 3, 30), end_date=date(2026, 4, 3),
    )
    leave_service.decide(leave_request=leave, approve=True)

    march = payroll_service.generate_payslip(run=run, staff=teacher)
    april_run = payroll_service.create_run(period_start=date(2026, 4, 1), period_end=date(2026, 4, 30))
    april = payroll_service.generate_payslip(run=april_run, staff=teacher)
    assert march.unpaid_leave_days == Decimal("2.00")
    assert april.unpaid_leave_days == Decimal("3.00")
    assert march.unpaid_leave_days + april.unpaid_leave_days == leave.days


def test_a_half_day_inside_the_period_still_counts_as_a_half(teacher, structure, run, unpaid_leave):
    leave = leave_service.request_leave(
        staff=teacher, leave_type=unpaid_leave,
        start_date=date(2026, 3, 10), end_date=date(2026, 3, 10), days="0.5",
    )
    leave_service.decide(leave_request=leave, approve=True)
    assert payroll_service.generate_payslip(run=run, staff=teacher).unpaid_leave_days == Decimal("0.50")


def test_staff_who_left_before_the_period_are_not_paid(teacher, clerk, structure, run):
    """BR-PAY-012. Someone who left in February gets no March payslip."""
    teacher.left_on = date(2026, 2, 27)
    teacher.save(update_fields=["left_on"])
    with pytest.raises(PayrollError) as exc:
        payroll_service.generate_payslip(run=run, staff=teacher)
    assert exc.value.code == "not_employed_in_period"
    result = payroll_service.generate_run(run=run)
    assert result["generated"] == []
    assert all(row["name"] != teacher.full_name for row in result["skipped"])


def test_staff_who_leave_during_the_period_are_still_paid(teacher, structure, run):
    teacher.left_on = date(2026, 3, 20)
    teacher.save(update_fields=["left_on"])
    assert payroll_service.generate_payslip(run=run, staff=teacher).net_pay > 0


def test_pay_runs_cannot_overlap(run):
    """BR-PAY-013. Overlapping runs would pay the same days twice."""
    with pytest.raises(PayrollError) as exc:
        payroll_service.create_run(period_start=date(2026, 3, 15), period_end=date(2026, 4, 14))
    assert exc.value.code == "run_overlaps"
    payroll_service.create_run(period_start=date(2026, 4, 1), period_end=date(2026, 4, 30))
