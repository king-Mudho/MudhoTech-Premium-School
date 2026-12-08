"""
The same measure at three levels: the whole school, each grade, and the
classes inside one grade.

A trend answers "is it getting better?"; a breakdown answers "where?". Every
figure is the one the KPI or trend for that module already computes, grouped
by the class the learner was enrolled in, so a breakdown never disagrees with
the headline above it.

BR-BI-006  A breakdown lists every grade (or every class in the chosen grade),
           including those with nothing recorded, so a quiet class shows as
           quiet instead of disappearing.
BR-BI-007  A rate with no denominator is `None` in a breakdown too.
BR-BI-008  Each measure is gated by the permission of the module it comes from,
           exactly as its KPI is.
"""

from __future__ import annotations

from django.db.models import (
    Count,
    DecimalField,
    ExpressionWrapper,
    F,
    FloatField,
    Q,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce

from apps.core.fields import ZERO

MONEY = DecimalField(max_digits=18, decimal_places=4)

LEVELS = ("school", "grade", "class")


class BreakdownError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


# ----------------------------------------------------------------- grouping


def _groups(level, grade):
    """
    The rows of the breakdown, in school order, and the lookup that maps a
    class-section id onto its row.
    """
    from apps.academics.models import ClassLevel, ClassSection

    if level == "school":
        return [{"id": None, "label": "Whole school"}], (lambda cs_id: None)

    if level == "grade":
        levels = list(ClassLevel.objects.filter(is_active=True).order_by("sequence", "name"))
        owner = dict(ClassSection.objects.values_list("pk", "class_level_id"))
        return (
            [{"id": lvl.pk, "label": lvl.name} for lvl in levels],
            lambda cs_id: owner.get(cs_id),
        )

    sections = ClassSection.objects.select_related("class_level", "section").filter(
        is_active=True
    )
    if grade is not None:
        sections = sections.filter(class_level_id=grade)
    sections = sections.order_by("class_level__sequence", "section__name")
    return (
        [{"id": cs.pk, "label": str(cs)} for cs in sections],
        lambda cs_id: cs_id,
    )


def _scope(queryset, path, *, level, grade):
    """Limit a queryset to one grade when the class level was asked for."""
    if level == "class" and grade is not None:
        return queryset.filter(**{f"{path}__class_level_id": grade})
    return queryset


def _fold(rows, key_of, fields):
    """Sum per-class-section rows into the requested groups."""
    totals = {}
    for row in rows:
        key = key_of(row["cs"])
        bucket = totals.setdefault(key, {name: 0 for name in fields})
        for name in fields:
            bucket[name] = bucket[name] + (row[name] or 0)
    return totals


# ----------------------------------------------------------------- measures


def _enrolment(*, year, date_from, date_to, level, grade, key_of):
    from apps.learners.models import Enrolment

    base = _scope(
        Enrolment.objects.filter(
            academic_year=year, is_active=True, learner__is_active=True
        ),
        "class_section",
        level=level,
        grade=grade,
    )
    rows = base.values(cs=F("class_section_id")).annotate(
        female=Count("id", filter=Q(learner__gender="female")),
        male=Count("id", filter=Q(learner__gender="male")),
        other=Count("id", filter=~Q(learner__gender__in=("female", "male"))),
    )
    folded = _fold(rows, key_of, ("female", "male", "other"))
    for bucket in folded.values():
        bucket["learners"] = bucket["female"] + bucket["male"] + bucket["other"]

    totals = {"female": 0, "male": 0, "other": 0}
    for bucket in folded.values():
        for name in totals:
            totals[name] += bucket[name]
    composition = [
        {"key": "female", "label": "Female", "value": totals["female"]},
        {"key": "male", "label": "Male", "value": totals["male"]},
    ]
    if totals["other"]:
        composition.append({"key": "other", "label": "Other", "value": totals["other"]})
    return folded, composition, "learners"


def _attendance(*, year, date_from, date_to, level, grade, key_of):
    from apps.attendance.models import LearnerAttendance

    marks = _scope(
        LearnerAttendance.objects.filter(
            enrolment__academic_year=year, date__gte=date_from, date__lte=date_to
        ),
        "enrolment__class_section",
        level=level,
        grade=grade,
    )
    counted_marks = marks.filter(attendance_type__is_excluded_from_rate=False)
    rows = counted_marks.values(cs=F("enrolment__class_section_id")).annotate(
        days_counted=Count("id"),
        days_present=Count("id", filter=Q(attendance_type__counts_as_absence=False)),
    )
    folded = _fold(rows, key_of, ("days_counted", "days_present"))
    for bucket in folded.values():
        counted = bucket["days_counted"]
        # BR-BI-007. No register taken is not 0% attendance.
        bucket["attendance_rate"] = (
            round(bucket["days_present"] / counted * 100, 2) if counted else None
        )

    composition = [
        {"key": str(row["attendance_type_id"]), "label": row["attendance_type__name"], "value": row["n"]}
        for row in marks.values("attendance_type_id", "attendance_type__name", "attendance_type__sequence")
        .annotate(n=Count("id"))
        .order_by("attendance_type__sequence", "attendance_type__name")
    ]
    return folded, composition, "attendance_rate"


def _results(*, year, date_from, date_to, level, grade, key_of):
    from apps.examinations.models import ExamResult

    results = _scope(
        ExamResult.objects.filter(
            enrolment__academic_year=year,
            was_present=True,
            marks_obtained__isnull=False,
            paper__full_marks__gt=0,
        ),
        "enrolment__class_section",
        level=level,
        grade=grade,
    )
    percent = ExpressionWrapper(
        F("marks_obtained") * 100.0 / F("paper__full_marks"), output_field=FloatField()
    )
    rows = results.values(cs=F("enrolment__class_section_id")).annotate(
        results_counted=Count("id"), score_total=Sum(percent)
    )
    folded = _fold(rows, key_of, ("results_counted", "score_total"))
    for bucket in folded.values():
        n = bucket.pop("results_counted")
        total = bucket.pop("score_total")
        bucket["results_counted"] = n
        bucket["average_score"] = round(float(total) / n, 2) if n else None

    bands = results.annotate(pct=percent).aggregate(
        below_40=Count("id", filter=Q(pct__lt=40)),
        from_40=Count("id", filter=Q(pct__gte=40, pct__lt=60)),
        from_60=Count("id", filter=Q(pct__gte=60, pct__lt=80)),
        from_80=Count("id", filter=Q(pct__gte=80)),
    )
    composition = [
        {"key": "below_40", "label": "Below 40%", "value": bands["below_40"]},
        {"key": "from_40", "label": "40 to 59%", "value": bands["from_40"]},
        {"key": "from_60", "label": "60 to 79%", "value": bands["from_60"]},
        {"key": "from_80", "label": "80% and above", "value": bands["from_80"]},
    ]
    return folded, composition, "average_score"


def _fees(*, year, date_from, date_to, level, grade, key_of):
    from apps.billing.models import Invoice, InvoiceStatus, PaymentAllocation

    live = _scope(
        Invoice.objects.filter(academic_year=year).exclude(
            status__in=(InvoiceStatus.CANCELLED, InvoiceStatus.DRAFT)
        ),
        "enrolment__class_section",
        level=level,
        grade=grade,
    )
    # Billed and paid are summed separately: summing invoice totals across a
    # join to their allocations counts an invoice once per allocation.
    billed_rows = live.values(cs=F("enrolment__class_section_id")).annotate(
        billed=Coalesce(Sum("total"), Value(ZERO), output_field=MONEY)
    )
    paid_rows = (
        PaymentAllocation.objects.filter(invoice__in=live)
        .values(cs=F("invoice__enrolment__class_section_id"))
        .annotate(paid=Coalesce(Sum("amount"), Value(ZERO), output_field=MONEY))
    )
    folded = _fold(billed_rows, key_of, ("billed",))
    for key, bucket in _fold(paid_rows, key_of, ("paid",)).items():
        folded.setdefault(key, {"billed": ZERO})["paid"] = bucket["paid"]
    for bucket in folded.values():
        bucket.setdefault("paid", ZERO)
        bucket["billed"] = bucket["billed"] or ZERO
        bucket["paid"] = bucket["paid"] or ZERO
        bucket["outstanding"] = bucket["billed"] - bucket["paid"]

    labels = dict(InvoiceStatus.choices)
    composition = [
        {"key": row["status"], "label": labels.get(row["status"], row["status"]), "value": row["n"]}
        for row in live.values("status").annotate(n=Count("id")).order_by("status")
    ]
    order = [InvoiceStatus.ISSUED, InvoiceStatus.PART_PAID, InvoiceStatus.PAID]
    composition.sort(key=lambda item: order.index(item["key"]) if item["key"] in order else 99)
    return folded, composition, "outstanding"


def _discipline(*, year, date_from, date_to, level, grade, key_of):
    from apps.discipline.models import Incident

    incidents = _scope(
        Incident.objects.filter(occurred_on__gte=date_from, occurred_on__lte=date_to),
        "class_section",
        level=level,
        grade=grade,
    )
    rows = incidents.exclude(class_section__isnull=True).values(
        cs=F("class_section_id")
    ).annotate(incidents=Count("id"))
    folded = _fold(rows, key_of, ("incidents",))

    composition = [
        {"key": str(row["incident_type_id"]), "label": row["incident_type__name"], "value": row["n"]}
        for row in incidents.values("incident_type_id", "incident_type__name")
        .annotate(n=Count("id"))
        .order_by("-n", "incident_type__name")
    ]
    return folded, composition, "incidents"


MEASURES = {
    "enrolment": {
        "label": "Enrolment",
        "module": "learners.learner",
        "fn": _enrolment,
        "unit": "count",
        "fields": ("learners", "female", "male", "other"),
        "composition": "Learners by gender",
    },
    "attendance": {
        "label": "Attendance",
        "module": "attendance.report",
        "fn": _attendance,
        "unit": "percent",
        "fields": ("attendance_rate", "days_present", "days_counted"),
        "composition": "Marks by type",
    },
    "results": {
        "label": "Exam results",
        "module": "examinations.report_card",
        "fn": _results,
        "unit": "percent",
        "fields": ("average_score", "results_counted"),
        "composition": "Results by score band",
    },
    "fees": {
        "label": "Fees outstanding",
        "module": "billing.invoice",
        "fn": _fees,
        "unit": "money",
        "fields": ("outstanding", "billed", "paid"),
        "composition": "Invoices by status",
    },
    "discipline": {
        "label": "Discipline incidents",
        "module": "discipline.report",
        "fn": _discipline,
        "unit": "count",
        "fields": ("incidents",),
        "composition": "Incidents by type",
    },
}

_EMPTY = {
    "learners": 0, "female": 0, "male": 0, "other": 0,
    "attendance_rate": None, "days_present": 0, "days_counted": 0,
    "average_score": None, "results_counted": 0,
    "outstanding": ZERO, "billed": ZERO, "paid": ZERO,
    "incidents": 0,
}


def available_to(user) -> list[str]:
    """BR-BI-008. Which measures this person may break down."""
    if not getattr(user, "is_authenticated", False):
        return []
    return [
        key
        for key, spec in MEASURES.items()
        if user.is_superuser or user.has_module_action(spec["module"], "view")
    ]


def breakdown(user, *, measure, level="grade", grade=None, date_from, date_to, year=None):
    if measure not in MEASURES:
        raise BreakdownError(
            "unknown_measure",
            f"'{measure}' is not a measure. Choose one of: {', '.join(MEASURES)}.",
        )
    if level not in LEVELS:
        raise BreakdownError(
            "unknown_level", f"'{level}' is not a level. Choose school, grade or class."
        )
    if date_to < date_from:
        raise BreakdownError("range_backwards", "The end of the period is before its start.")
    if measure not in available_to(user):
        raise BreakdownError("not_permitted", "You do not have access to that measure.")

    if year is None:
        from apps.schoolsettings.models import AcademicYear

        year = AcademicYear.objects.filter(is_current=True).first()
        if year is None:
            raise BreakdownError(
                "no_current_year", "No academic year is marked current. Set one in Settings."
            )

    grade_label = None
    if level == "class" and grade is not None:
        from apps.academics.models import ClassLevel

        found = ClassLevel.objects.filter(pk=grade).first()
        if found is None:
            raise BreakdownError("unknown_grade", "That grade does not exist.")
        grade_label = found.name

    spec = MEASURES[measure]
    groups, key_of = _groups(level, grade)
    folded, composition, headline = spec["fn"](
        year=year, date_from=date_from, date_to=date_to,
        level=level, grade=grade, key_of=key_of,
    )

    rows = []
    for group in groups:
        values = {name: _EMPTY[name] for name in spec["fields"]}
        values.update({k: v for k, v in folded.get(group["id"], {}).items() if k in spec["fields"]})
        rows.append({"id": group["id"], "label": group["label"], **values})

    return {
        "measure": measure,
        "label": spec["label"],
        "unit": spec["unit"],
        "headline": headline,
        "fields": list(spec["fields"]),
        "level": level,
        "grade": grade,
        "grade_label": grade_label,
        "academic_year": year.name,
        "date_from": date_from,
        "date_to": date_to,
        "groups": rows,
        "composition_label": spec["composition"],
        "composition": composition,
    }
