"""
Calculating payroll.

★ **The whole point of this file.** `Payroll::payslip()` reads `basic`,
`total_allowance`, `total_deduction`, `tax` and `net_salary` straight off the
request and stores them. `net_salary` appears three times in the entire
controller: read from POST, validated as `trim|required`, written to the
database. The server never computes it, never checks it, and would never detect
a wrong one. The arithmetic lived in the browser.

Here nothing is accepted from a caller except *who* and *when*. Every figure is
derived, and the database refuses a payslip whose net does not equal its gross
less its deductions.

BR-PAY-001  Net pay is computed, never supplied.
BR-PAY-002  Money is Decimal; payroll has cents.
BR-PAY-003  A payslip's lines must sum to its totals.
BR-PAY-004  One payslip per employee per period.
BR-PAY-005  Unpaid leave is actually deducted.
BR-PAY-006  Percentage components resolve in a defined order.
BR-PAY-007  Net pay can never be negative.
BR-PAY-008  A payslip is generated against the structure in force on the pay date.
BR-PAY-009  An approved run is immutable.
BR-PAY-010  Payroll posts to the ledger.
BR-PAY-011  Unpaid leave is charged to the period its days fall in.
BR-PAY-012  Nobody who left before a period is paid for it.
BR-PAY-013  Pay runs never overlap.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.fields import ZERO
from apps.payroll.models import (
    ComponentBasis,
    ComponentKind,
    LeaveRequest,
    LeaveStatus,
    PayrollRun,
    PayrollRunStatus,
    Payslip,
    PayslipLine,
    SalaryStructure,
)
from apps.schoolsettings.services import numbering_service

QUANTUM = Decimal("0.0001")
HUNDRED = Decimal("100")

#: Default control accounts, from the seeded chart.
SALARIES_EXPENSE = "5200"
PAYROLL_LIABILITY = "2200"
BANK = "1100"


class PayrollError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _q(value) -> Decimal:
    return Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_UP)


def structure_for(staff, on_date) -> SalaryStructure:
    """
    The structure in force on a date — the latest one starting on or before it.

    BR-PAY-008. Legacy kept one mutable `staff_payroll` row per employee, so a
    pay rise rewrote history: every past payslip's basis silently became the new
    salary.
    """
    structure = (
        SalaryStructure.objects.filter(staff=staff, effective_from__lte=on_date)
        .prefetch_related("lines__component")
        .order_by("-effective_from")
        .first()
    )
    if structure is None:
        raise PayrollError(
            "no_salary_structure",
            f"{staff.full_name} has no salary structure effective on {on_date}.",
        )
    return structure


def unpaid_leave_days(staff, *, period_start, period_end) -> Decimal:
    """
    Approved unpaid-leave days falling inside the period.

    BR-PAY-005. Legacy counted leave in `create()` — and then hardcoded
    `'leave_deduction' => '0'` in the insert, so none of it ever reached a
    payslip.
    """
    requests = LeaveRequest.objects.filter(
        staff=staff,
        status=LeaveStatus.APPROVED,
        leave_type__is_paid=False,
        start_date__lte=period_end,
        end_date__gte=period_start,
    )
    total = ZERO
    for leave in requests:
        # BR-PAY-011. A request that runs into the next period is charged in
        # proportion to its working days on each side, so the days are never
        # deducted twice and a half day stays a half day.
        inside = _working_days(max(leave.start_date, period_start), min(leave.end_date, period_end))
        whole = _working_days(leave.start_date, leave.end_date)
        if whole == 0:
            continue
        total += Decimal(leave.days) if inside == whole else Decimal(leave.days) * inside / whole
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate(
    *, staff, structure, period_start, period_end, working_days=None
) -> dict:
    """
    Everything on a payslip, computed.

    Order matters and is fixed: fixed earnings and percent-of-basic first, then
    gross, then percent-of-gross components, then deductions. A percent-of-gross
    deduction that resolved before the earnings it depends on would produce a
    different answer depending on the order rows happened to come back in — which
    is the kind of instability that makes a payroll impossible to audit.
    """
    basic = _q(structure.basic_salary)
    lines = list(structure.lines.select_related("component").all())

    earnings = []
    deductions = []
    gross = basic

    # Pass one: everything that does not depend on gross.
    for line in sorted(lines, key=lambda x: (x.component.sequence, x.component.code)):
        component = line.component
        if not component.is_active:
            continue
        if component.basis == ComponentBasis.PERCENT_OF_GROSS:
            continue

        if component.basis == ComponentBasis.FIXED:
            amount = _q(line.amount)
            percent = None
        else:  # percent of basic
            percent = _q(line.percent)
            amount = _q(basic * percent / HUNDRED)

        entry = {
            "component": component,
            "kind": component.kind,
            "description": component.name,
            "percent_applied": percent,
            "amount": amount,
        }
        if component.kind == ComponentKind.EARNING:
            earnings.append(entry)
            gross += amount
        else:
            deductions.append(entry)

    # Pass two: now that gross is known, resolve what depends on it.
    for line in sorted(lines, key=lambda x: (x.component.sequence, x.component.code)):
        component = line.component
        if not component.is_active or component.basis != ComponentBasis.PERCENT_OF_GROSS:
            continue
        percent = _q(line.percent)
        amount = _q(gross * percent / HUNDRED)
        entry = {
            "component": component,
            "kind": component.kind,
            "description": component.name,
            "percent_applied": percent,
            "amount": amount,
        }
        if component.kind == ComponentKind.EARNING:
            # An earning based on gross would be self-referential; the pass-one
            # gross is used deliberately and the line is recorded as such.
            earnings.append(entry)
            gross += amount
        else:
            deductions.append(entry)

    total_deductions = sum((entry["amount"] for entry in deductions), ZERO)

    # Unpaid leave, pro-rated against the working days in the period.
    days = working_days or _working_days(period_start, period_end)
    unpaid = unpaid_leave_days(staff, period_start=period_start, period_end=period_end)
    leave_deduction = ZERO
    if unpaid > ZERO and days > 0:
        daily_rate = gross / Decimal(days)
        leave_deduction = _q(daily_rate * unpaid)

    net = _q(gross - total_deductions - leave_deduction)
    if net < ZERO:
        # BR-PAY-007. Legacy could and would store a negative net, because it
        # stored whatever the browser sent.
        raise PayrollError(
            "net_pay_negative",
            f"{staff.full_name}'s deductions ({_q(total_deductions + leave_deduction)}) "
            f"exceed gross pay ({_q(gross)}).",
        )

    return {
        "basic": basic,
        "earnings": earnings,
        "deductions": deductions,
        "gross_earnings": _q(gross),
        "total_deductions": _q(total_deductions),
        "leave_deduction": leave_deduction,
        "net_pay": net,
        "working_days": days,
        "unpaid_leave_days": unpaid,
    }


def _working_days(period_start, period_end) -> int:
    """
    Weekdays in the period.

    A calendar-day denominator would under-deduct leave by roughly two sevenths,
    because an employee is not paid for Saturdays as such.
    """
    from datetime import timedelta

    days = 0
    current = period_start
    while current <= period_end:
        if current.weekday() < 5:
            days += 1
        current += timedelta(days=1)
    return days


@transaction.atomic
def create_run(*, period_start, period_end, name=None, note="", user=None) -> PayrollRun:
    if period_end < period_start:
        raise PayrollError("period_reversed", "The period ends before it starts.")
    if PayrollRun.objects.filter(
        period_start=period_start, period_end=period_end
    ).exists():
        raise PayrollError("run_exists", "A run for that period already exists.")
    # BR-PAY-013. Overlapping runs would pay the shared days twice.
    clash = PayrollRun.objects.filter(
        period_start__lte=period_end, period_end__gte=period_start
    ).order_by("period_start").first()
    if clash:
        raise PayrollError(
            "run_overlaps",
            f"{clash.name} ({clash.period_start} to {clash.period_end}) already covers part of that period.",
        )

    return PayrollRun.objects.create(
        period_start=period_start,
        period_end=period_end,
        name=name or period_start.strftime("%B %Y"),
        note=note,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def generate_payslip(*, run, staff, user=None) -> Payslip:
    """
    Compute and store one payslip. Nothing here is supplied by the caller.

    BR-PAY-004 — one per employee per period, enforced by a unique constraint as
    well as this check, because legacy's `checkPayslip` guard was the only thing
    standing between an employee and two payslips.
    """
    # Lock the run: approval locks it too, so no payslip is added to a run
    # whose total is being posted.
    run = PayrollRun.objects.select_for_update().get(pk=run.pk)
    if run.status != PayrollRunStatus.DRAFT:
        raise PayrollError(
            "run_not_draft",
            f"{run.name} is {run.get_status_display().lower()} and cannot be changed.",
        )
    # BR-PAY-012. Leaving during the period is still paid (any pro-rating is a
    # policy decision); leaving before it is not.
    if staff.left_on and staff.left_on < run.period_start:
        raise PayrollError(
            "not_employed_in_period",
            f"{staff.full_name} left on {staff.left_on}, before {run.name} began.",
        )
    if Payslip.objects.filter(run=run, staff=staff).exists():
        raise PayrollError(
            "payslip_exists", f"{staff.full_name} already has a payslip for {run.name}."
        )

    structure = structure_for(staff, run.period_end)
    result = calculate(
        staff=staff,
        structure=structure,
        period_start=run.period_start,
        period_end=run.period_end,
    )

    payslip = Payslip.objects.create(
        number=numbering_service.allocate("payslip"),
        run=run,
        staff=staff,
        structure=structure,
        basic=result["basic"],
        gross_earnings=result["gross_earnings"],
        total_deductions=result["total_deductions"],
        leave_deduction=result["leave_deduction"],
        net_pay=result["net_pay"],
        working_days=result["working_days"],
        unpaid_leave_days=result["unpaid_leave_days"],
        created_by=user,
        updated_by=user,
    )
    PayslipLine.objects.bulk_create(
        [
            PayslipLine(
                payslip=payslip,
                component=entry["component"],
                kind=entry["kind"],
                description=entry["description"],
                percent_applied=entry["percent_applied"],
                amount=entry["amount"],
                sequence=index,
                created_by=user,
                updated_by=user,
            )
            for index, entry in enumerate(result["earnings"] + result["deductions"])
        ]
    )
    return payslip


@transaction.atomic
def generate_run(*, run, staff_queryset=None, user=None) -> dict:
    """
    Generate payslips for everyone with a structure in force.

    Employees without one are reported rather than skipped silently — a missing
    salary structure is an administrative gap somebody has to close, not a
    person to leave unpaid without comment.
    """
    from apps.staff.models import StaffProfile

    staff_list = staff_queryset if staff_queryset is not None else StaffProfile.objects.all()
    # BR-PAY-012. People who had left before the period are not candidates at
    # all, rather than a growing list of "skipped" former staff every month.
    staff_list = staff_list.exclude(left_on__lt=run.period_start)
    generated, skipped = [], []
    for staff in staff_list:
        if Payslip.objects.filter(run=run, staff=staff).exists():
            continue
        try:
            payslip = generate_payslip(run=run, staff=staff, user=user)
        except PayrollError as exc:
            skipped.append({"staff": staff.pk, "name": staff.full_name, "reason": exc.code})
            continue
        generated.append(payslip.number)

    return {"generated": generated, "skipped": skipped}


@transaction.atomic
def delete_payslip(*, payslip) -> None:
    run = PayrollRun.objects.select_for_update().get(pk=payslip.run_id)
    if run.status != PayrollRunStatus.DRAFT:
        raise PayrollError(
            "run_not_draft", "The run is no longer a draft. Payslips are fixed."
        )
    payslip.hard_delete() if hasattr(payslip, "hard_delete") else payslip.delete()


@transaction.atomic
def approve_run(*, run, user=None) -> PayrollRun:
    """
    Approve a run and post the cost to the ledger.

        Dr Salaries and Wages   gross earnings
            Cr Payroll Liabilities   net pay
            Cr <each deduction's account>   its total

    BR-PAY-009 — once approved, nothing about the run changes. Legacy had no
    approval step at all: a payslip existed the moment the form was submitted.
    """
    from apps.finance.models import Account
    from apps.finance.services import posting_service
    from apps.finance.services.posting_service import FinanceError

    # BR-PAY-009. Lock, so approving twice at once posts the run once.
    run = PayrollRun.objects.select_for_update().get(pk=run.pk)
    if run.status != PayrollRunStatus.DRAFT:
        raise PayrollError("run_not_draft", f"{run.name} is already approved.")

    payslips = list(run.payslips.prefetch_related("lines__component"))
    if not payslips:
        raise PayrollError("run_is_empty", "That run has no payslips.")

    def account(code):
        obj = Account.objects.filter(code=code, is_active=True).first()
        if obj is None:
            raise PayrollError(
                "chart_not_configured",
                f"Account {code} is missing from the chart of accounts.",
            )
        return obj

    gross = sum((p.gross_earnings for p in payslips), ZERO)
    net = sum((p.net_pay for p in payslips), ZERO)
    leave = sum((p.leave_deduction for p in payslips), ZERO)

    # Deductions are grouped by the account each component points at, so PAYE
    # and pension land in their own liabilities rather than one lump.
    by_account = {}
    for payslip in payslips:
        for line in payslip.lines.all():
            if line.kind != ComponentKind.DEDUCTION:
                continue
            target = line.component.account or account(PAYROLL_LIABILITY)
            by_account.setdefault(target.pk, {"account": target, "total": ZERO})
            by_account[target.pk]["total"] += line.amount

    lines = [
        {
            "account": account(SALARIES_EXPENSE),
            # The cost to the school is the gross, less any unpaid leave not
            # worked — that is never an expense.
            "debit": _q(gross - leave),
            "description": f"Payroll {run.name}",
            "sequence": 0,
        }
    ]
    sequence = 1
    for entry in by_account.values():
        lines.append(
            {
                "account": entry["account"],
                "credit": _q(entry["total"]),
                "description": f"Deductions — {entry['account'].name}",
                "sequence": sequence,
            }
        )
        sequence += 1
    lines.append(
        {
            "account": account(PAYROLL_LIABILITY),
            "credit": _q(net),
            "description": f"Net pay owed — {run.name}",
            "sequence": sequence,
        }
    )

    try:
        entry = posting_service.create_entry(
            entry_date=run.period_end,
            narration=f"Payroll {run.name}",
            reference=f"PAY-{run.pk}",
            lines=lines,
            user=user,
        )
    except FinanceError as exc:
        raise PayrollError(exc.code, exc.message) from exc

    run.status = PayrollRunStatus.APPROVED
    run.approved_at = timezone.now()
    run.approved_by = user
    run.journal_entry = entry
    run.updated_by = user
    run.save(
        update_fields=[
            "status", "approved_at", "approved_by", "journal_entry",
            "updated_by", "updated_at",
        ]
    )
    return run


@transaction.atomic
def mark_paid(*, run, paid_on=None, cash_account=None, user=None) -> PayrollRun:
    """
        Dr Payroll Liabilities   net pay
            Cr Bank

    Separate from approval, because approving payroll and actually releasing the
    money are different acts by different people.
    """
    from apps.finance.models import Account
    from apps.finance.services import posting_service
    from apps.finance.services.posting_service import FinanceError

    run = PayrollRun.objects.select_for_update().get(pk=run.pk)
    if run.status != PayrollRunStatus.APPROVED:
        raise PayrollError(
            "run_not_approved", f"{run.name} must be approved before it is paid."
        )

    net = run.payslips.aggregate(t=Sum("net_pay"))["t"] or ZERO
    paid_on = paid_on or run.period_end

    def account(code):
        obj = Account.objects.filter(code=code, is_active=True).first()
        if obj is None:
            raise PayrollError(
                "chart_not_configured",
                f"Account {code} is missing from the chart of accounts.",
            )
        return obj

    try:
        entry = posting_service.create_entry(
            entry_date=paid_on,
            narration=f"Payroll paid — {run.name}",
            reference=f"PAY-{run.pk}",
            lines=[
                {"account": account(PAYROLL_LIABILITY), "debit": _q(net), "sequence": 0},
                {
                    "account": cash_account or account(BANK),
                    "credit": _q(net),
                    "sequence": 1,
                },
            ],
            user=user,
        )
    except FinanceError as exc:
        raise PayrollError(exc.code, exc.message) from exc

    run.status = PayrollRunStatus.PAID
    run.paid_on = paid_on
    run.payment_entry = entry
    run.updated_by = user
    run.save(
        update_fields=["status", "paid_on", "payment_entry", "updated_by", "updated_at"]
    )
    return run


def payslip_detail(payslip) -> dict:
    """Everything needed to render or print a payslip."""
    lines = payslip.lines.select_related("component").all()
    return {
        "number": payslip.number,
        "period": payslip.run.name,
        "period_start": payslip.run.period_start,
        "period_end": payslip.run.period_end,
        "staff": payslip.staff.full_name,
        "employee_id": payslip.staff.employee_id,
        "basic": payslip.basic,
        "earnings": [
            {
                "description": line.description,
                "percent": line.percent_applied,
                "amount": line.amount,
            }
            for line in lines
            if line.kind == ComponentKind.EARNING
        ],
        "deductions": [
            {
                "description": line.description,
                "percent": line.percent_applied,
                "amount": line.amount,
            }
            for line in lines
            if line.kind == ComponentKind.DEDUCTION
        ],
        "gross_earnings": payslip.gross_earnings,
        "total_deductions": payslip.total_deductions,
        "leave_deduction": payslip.leave_deduction,
        "unpaid_leave_days": payslip.unpaid_leave_days,
        "working_days": payslip.working_days,
        "net_pay": payslip.net_pay,
        "status": payslip.run.status,
    }
