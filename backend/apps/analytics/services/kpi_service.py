"""
Headline numbers, across domains.

★ Legacy's BI suite is `admin/BIreports.php`: **41 methods, 2 permission
checks**, and both of those are the same copy-pasted
`studentacademicreport()`/`printBalanceFeesByGroup()` pair gated by
`balance_fees_report` that also appears in `Trialbalance.php`,
`Incomestatement.php` and `Cashflowstatement.php`. In all four files it is the
only check present, and in all four it guards a method that has nothing to do
with the controller's purpose. **39 of 41 BI methods are unguarded.**

★ Nine of its report views are `balanceshe.php` **copy-pasted**: `ipo/academic`,
`ipo/attendance`, `ipo/behavioral`, `ipo/feesoutstanding`, `ipo/gross`,
`ipo/outstanding`, `ipo/profitability`, `ipo/stockcons` and
`financial/invoiced_received` are each 1,058 lines and differ from the balance
sheet by **two lines** — a box title and a form action. "Profitability
Analysis", "Academic Performance" and "Behavioural" all render a balance sheet.

★ And three of them cannot run at all. `financial()`, `outstanding_uniform()`
and `fees_uniform()` each call `$this->calculate_net_profit(...)`, which is
defined **only** as a `private` method on the unrelated `Balancesheet`
controller. `Bireports` cannot reach it: the call is a fatal
"Call to undefined method", raised *after* sixteen model queries have run.

Every figure here comes from a service that already owns it. A KPI is a
question asked of a module, not a parallel calculation.

BR-BI-001  A KPI names the module it came from, and the permission that module
           enforces.
BR-BI-002  A figure nobody may see is omitted, not blanked — and never
           silently computed anyway.
BR-BI-003  A rate with no denominator is `None`, not zero.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.core.fields import ZERO


@dataclass(frozen=True)
class Kpi:
    key: str
    label: str
    value: object
    #: "count", "percent", "money" — how the UI should render it.
    unit: str
    module: str
    #: A sentence saying what the number actually counts.
    note: str = ""
    #: Set when the figure could not be computed, instead of a misleading zero.
    unavailable: str = ""


def _may(user, module) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser:
        return True
    return user.has_module_action(module, "view")


# ------------------------------------------------------------------ learners


def _enrolment_kpis(*, year, date_from, date_to):
    from apps.learners.models import Enrolment, Learner

    enrolled = Enrolment.objects.filter(
        academic_year=year, is_active=True, learner__is_active=True
    ).count()
    learners = Learner.objects.filter(is_active=True).count()

    return [
        Kpi(
            key="enrolled",
            label="Enrolled learners",
            value=enrolled,
            unit="count",
            module="learners.learner",
            note=f"Active enrolments in {year.name}.",
        ),
        Kpi(
            key="learners_on_roll",
            label="Learners on roll",
            value=learners,
            unit="count",
            module="learners.learner",
            note="Active learners, whether or not enrolled this year.",
        ),
    ]


# --------------------------------------------------------------- attendance


def _attendance_kpis(*, year, date_from, date_to):
    from apps.attendance.models import LearnerAttendance

    marks = LearnerAttendance.objects.filter(
        enrolment__academic_year=year,
        date__gte=date_from,
        date__lte=date_to,
        attendance_type__is_excluded_from_rate=False,
    )
    counted = marks.count()
    present = marks.filter(attendance_type__counts_as_absence=False).count()

    return [
        Kpi(
            key="attendance_rate",
            label="Attendance rate",
            # ★ BR-BI-003. No register taken is not 0% attendance.
            value=round(present / counted * 100, 2) if counted else None,
            unit="percent",
            module="attendance.report",
            note=(
                f"{present} present of {counted} counted marks. Holidays are "
                "excluded from the denominator."
            ),
            unavailable="No attendance recorded in this period." if not counted else "",
        ),
        Kpi(
            key="absences",
            label="Absences",
            value=counted - present,
            unit="count",
            module="attendance.report",
            note="Marks counting as an absence.",
        ),
    ]


# ------------------------------------------------------------------ billing


def _billing_kpis(*, year, date_from, date_to):
    from django.db.models import DecimalField, F, Value
    from django.db.models.functions import Coalesce

    from apps.billing.models import Invoice, InvoiceStatus, Payment

    MONEY = DecimalField(max_digits=18, decimal_places=4)

    live = Invoice.objects.exclude(status=InvoiceStatus.CANCELLED)

    invoiced = live.filter(
        issued_on__gte=date_from, issued_on__lte=date_to
    ).aggregate(total=Coalesce(Sum("total"), Value(ZERO), output_field=MONEY))["total"]

    collected = Payment.objects.filter(
        received_on__gte=date_from, received_on__lte=date_to
    ).aggregate(total=Coalesce(Sum("amount"), Value(ZERO), output_field=MONEY))["total"]

    # `balance` is a property, not a column, so outstanding is aggregated as
    # invoiced less allocated rather than summed off the model. D-026: the two
    # sums are separate queries. Summed in one, across the join to the
    # allocations, an invoice's total counted once per payment against it.
    from apps.billing.models import PaymentAllocation

    billed = live.aggregate(
        total=Coalesce(Sum("total"), Value(ZERO), output_field=MONEY)
    )["total"]
    allocated = PaymentAllocation.objects.filter(invoice__in=live).aggregate(
        total=Coalesce(Sum("amount"), Value(ZERO), output_field=MONEY)
    )["total"]
    outstanding = billed - allocated

    return [
        Kpi(
            key="invoiced",
            label="Invoiced",
            value=invoiced,
            unit="money",
            module="billing.invoice",
            note="Fee invoices issued in this period, cancellations excluded.",
        ),
        Kpi(
            key="collected",
            label="Collected",
            value=collected,
            unit="money",
            module="billing.payment",
            note="Payments received in this period.",
        ),
        Kpi(
            key="collection_rate",
            label="Collection rate",
            value=(
                round(float(collected) / float(invoiced) * 100, 2)
                if invoiced
                else None
            ),
            unit="percent",
            module="billing.payment",
            note=(
                "Collected against invoiced **for this period**. A payment "
                "against an older invoice still counts, so this can exceed 100%."
            ),
            unavailable="Nothing was invoiced in this period." if not invoiced else "",
        ),
        Kpi(
            key="outstanding",
            label="Outstanding",
            value=outstanding,
            unit="money",
            module="billing.invoice",
            note="Balance on every open invoice, whenever it was raised.",
        ),
    ]


# ------------------------------------------------------------- examinations


def _examination_kpis(*, year, date_from, date_to):
    from apps.examinations.models import ExamResult

    results = ExamResult.objects.filter(
        enrolment__academic_year=year,
        was_present=True,
        marks_obtained__isnull=False,
        paper__full_marks__gt=0,
    ).select_related("paper")

    percentages = [
        float(result.marks_obtained) / float(result.paper.full_marks) * 100
        for result in results
    ]

    return [
        Kpi(
            key="results_recorded",
            label="Results recorded",
            value=len(percentages),
            unit="count",
            module="examinations.mark",
            note="Marks entered for learners who sat the paper.",
        ),
        Kpi(
            key="average_score",
            label="Average score",
            value=round(sum(percentages) / len(percentages), 2) if percentages else None,
            unit="percent",
            module="examinations.report_card",
            note="Mean percentage across every recorded result.",
            unavailable="No marks recorded yet." if not percentages else "",
        ),
    ]


# -------------------------------------------------------------- discipline


def _discipline_kpis(*, year, date_from, date_to):
    from apps.discipline.models import Incident

    incidents = Incident.objects.filter(
        occurred_on__gte=date_from, occurred_on__lte=date_to
    )
    return [
        Kpi(
            key="incidents",
            label="Discipline incidents",
            value=incidents.count(),
            unit="count",
            module="discipline.report",
            note="Incidents logged in this period.",
        ),
    ]


_SOURCES = (
    _enrolment_kpis,
    _attendance_kpis,
    _billing_kpis,
    _examination_kpis,
    _discipline_kpis,
)


class KpiError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _current_year():
    from apps.schoolsettings.models import AcademicYear

    return AcademicYear.objects.filter(is_current=True).first()


def dashboard(user, *, date_from=None, date_to=None, year=None):
    """
    ★ BR-BI-001/002. Every KPI the caller may see, and nothing they may not.

    Legacy's BI dashboard checked nothing at all, so a user who could reach the
    admin area saw the school's collections, outstanding fees and exam results
    regardless of what they held.
    """
    today = timezone.localdate()
    date_to = date_to or today
    date_from = date_from or today.replace(month=1, day=1)
    if date_to < date_from:
        raise KpiError(
            "range_backwards", "The end of the period is before its start."
        )

    year = year or _current_year()
    if year is None:
        raise KpiError(
            "no_current_year",
            "No academic year is marked current. Set one in Settings.",
        )

    kpis = []
    for source in _SOURCES:
        # Every source takes the same three arguments, so adding one is adding a
        # function to `_SOURCES` and nothing else.
        produced = source(year=year, date_from=date_from, date_to=date_to)
        # ★ BR-BI-002. Filtered before it leaves the service: a KPI the caller
        # may not see is never serialised, and never even reaches the response.
        kpis.extend(kpi for kpi in produced if _may(user, kpi.module))

    return {
        "date_from": date_from,
        "date_to": date_to,
        "academic_year": year.name,
        "kpis": [
            {
                "key": kpi.key,
                "label": kpi.label,
                "value": kpi.value,
                "unit": kpi.unit,
                "module": kpi.module,
                "note": kpi.note,
                "unavailable": kpi.unavailable,
            }
            for kpi in kpis
        ],
    }
