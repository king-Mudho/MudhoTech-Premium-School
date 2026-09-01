"""
The same measure, month by month.

★ Legacy's BI suite has no notion of a series at all. Every one of its 41
methods takes a `date_from`/`date_to` pair and produces one number for that
window — so "is collection improving?" could only be answered by running the
same screen twelve times and writing the answers down.

Nine of those screens rendered a **balance sheet** regardless of their title,
and three of them fatal-error before rendering anything.

BR-BI-004  A series covers every month in the range, including the months with
           nothing in them — a gap is a zero on the chart, not a missing point.
BR-BI-005  A rate is `None` where its denominator is zero, and the chart is told
           so rather than being handed a misleading 0%.
"""

from __future__ import annotations

from datetime import date

from django.db.models import DecimalField, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.core.fields import ZERO

MONEY = DecimalField(max_digits=18, decimal_places=4)


class TrendError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def months_between(date_from, date_to):
    """
    ★ BR-BI-004. Every month in the range, in order, including empty ones.

    A series that omits its empty months draws a chart that lies about time.
    """
    months = []
    year, month = date_from.year, date_from.month
    while (year, month) <= (date_to.year, date_to.month):
        start = date(year, month, 1)
        if month == 12:
            end = date(year, 12, 31)
            year, month = year + 1, 1
        else:
            end = date(year, month + 1, 1) - _one_day()
            month += 1
        months.append((start, end))
    return months


def _one_day():
    from datetime import timedelta

    return timedelta(days=1)


def _label(start):
    return start.strftime("%Y-%m")


# ------------------------------------------------------------------- series


def _collections(start, end, *, year):
    from apps.billing.models import Invoice, InvoiceStatus, Payment

    invoiced = (
        Invoice.objects.exclude(status=InvoiceStatus.CANCELLED)
        .filter(issued_on__gte=start, issued_on__lte=end)
        .aggregate(total=Coalesce(Sum("total"), Value(ZERO), output_field=MONEY))
    )["total"]
    collected = Payment.objects.filter(
        received_on__gte=start, received_on__lte=end
    ).aggregate(total=Coalesce(Sum("amount"), Value(ZERO), output_field=MONEY))["total"]

    return {
        "invoiced": invoiced,
        "collected": collected,
        "collection_rate": (
            round(float(collected) / float(invoiced) * 100, 2) if invoiced else None
        ),
    }


def _attendance(start, end, *, year):
    from apps.attendance.models import LearnerAttendance

    marks = LearnerAttendance.objects.filter(
        enrolment__academic_year=year,
        date__gte=start,
        date__lte=end,
        attendance_type__is_excluded_from_rate=False,
    )
    counted = marks.count()
    present = marks.filter(attendance_type__counts_as_absence=False).count()

    return {
        "days_counted": counted,
        "days_present": present,
        # ★ BR-BI-005. A month with no registers is not a month of 0% attendance.
        "attendance_rate": round(present / counted * 100, 2) if counted else None,
    }


def _incidents(start, end, *, year):
    from apps.discipline.models import Incident

    return {
        "incidents": Incident.objects.filter(
            occurred_on__gte=start, occurred_on__lte=end
        ).count()
    }


SERIES = {
    "collections": {
        "label": "Fee collections",
        "module": "billing.payment",
        "fn": _collections,
        "measures": ("invoiced", "collected", "collection_rate"),
    },
    "attendance": {
        "label": "Attendance",
        "module": "attendance.report",
        "fn": _attendance,
        "measures": ("days_counted", "days_present", "attendance_rate"),
    },
    "discipline": {
        "label": "Discipline incidents",
        "module": "discipline.report",
        "fn": _incidents,
        "measures": ("incidents",),
    },
}


def available_to(user) -> list[str]:
    """Which series this person may ask for."""
    if not getattr(user, "is_authenticated", False):
        return []
    if user.is_superuser:
        return sorted(SERIES)
    return sorted(
        key
        for key, spec in SERIES.items()
        if user.has_module_action(spec["module"], "view")
    )


def trend(user, *, series, date_from, date_to, year=None):
    """
    ★ One measure, month by month, over a range legacy could only sample.
    """
    if series not in SERIES:
        raise TrendError(
            "unknown_series",
            f"'{series}' is not a series. Choose one of: "
            + ", ".join(sorted(SERIES)),
        )
    if date_to < date_from:
        raise TrendError(
            "range_backwards", "The end of the period is before its start."
        )
    if series not in available_to(user):
        raise TrendError(
            "not_permitted", "You do not have access to that series."
        )

    months = months_between(date_from, date_to)
    if len(months) > 60:
        # Five years of points is already more than a chart can say anything
        # with; beyond that it is a database scan nobody reads.
        raise TrendError(
            "range_too_long", "A trend covers at most 60 months."
        )

    spec = SERIES[series]
    if year is None:
        from apps.schoolsettings.models import AcademicYear

        year = AcademicYear.objects.filter(is_current=True).first()
        if year is None and series == "attendance":
            raise TrendError(
                "no_current_year",
                "No academic year is marked current. Set one in Settings.",
            )

    points = []
    for start, end in months:
        row = {"month": _label(start), "start": start, "end": end}
        row.update(spec["fn"](start, end, year=year))
        points.append(row)

    return {
        "series": series,
        "label": spec["label"],
        "measures": list(spec["measures"]),
        "date_from": date_from,
        "date_to": date_to,
        "points": points,
        "months": len(points),
    }
