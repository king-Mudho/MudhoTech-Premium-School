"""
The decisions that can only be made once everything else has landed.

Which year is current is the obvious one: it cannot be settled while reading
`sessions`, because the honest answer depends on where the enrolments turned out
to be.
"""

from __future__ import annotations

from apps.schoolsettings.models import AcademicTerm, AcademicYear

from ..context import MigrationContext
from ..models import Severity
from ..registry import register
from .reference import FULL_YEAR_TERM


@register(
    "finalise",
    depends_on=("reference", "people", "enrolment", "billing", "examinations", "access"),
    legacy_tables=("sch_settings",),
    description="Current year and term, once the data is in.",
)
def load_finalise(ctx: MigrationContext) -> None:
    _current_year(ctx)


def _current_year(ctx: MigrationContext) -> None:
    """
    Exactly one year is current, and legacy cannot tell us which.

    `sessions.is_active` holds **`'no'` on every row** in every source examined,
    including the year the school is actually teaching — so the column is not an
    answer. `sch_settings.session_id` is, when it is set.

    Failing that, the latest year that has enrolments behind it. Not the latest
    row: the vendor seeds sessions years ahead — 2027-28, 2028-29 and 2029-30 are
    all present in the shipped data — so "newest" would make an empty future
    year current and hide every learner in the system.
    """
    chosen = None
    reason = ""

    for row in ctx.rows("sch_settings"):
        year_pk = ctx.resolve("sessions", row.get("session_id"))
        if year_pk:
            chosen = AcademicYear.objects.filter(pk=year_pk).first()
            reason = "`sch_settings.session_id`"
        break

    if chosen is None:
        chosen = (
            AcademicYear.objects.filter(enrolments__isnull=False)
            .order_by("-start_date", "-name")
            .distinct()
            .first()
        )
        reason = "the latest year that has enrolments"

    if chosen is None:
        ctx.issue(Severity.NOTICE, "no_current_year", "sessions",
                  detail="No year has enrolments; none was made current.")
        return

    AcademicYear.objects.exclude(pk=chosen.pk).filter(is_current=True).update(
        is_current=False
    )
    AcademicYear.objects.filter(pk=chosen.pk).update(is_current=True)

    term = (
        AcademicTerm.objects.filter(year=chosen, name=FULL_YEAR_TERM).first()
        or AcademicTerm.objects.filter(year=chosen).first()
    )
    if term is not None:
        AcademicTerm.objects.exclude(pk=term.pk).filter(is_current=True).update(
            is_current=False
        )
        AcademicTerm.objects.filter(pk=term.pk).update(is_current=True)

    ctx.issue(
        Severity.NOTICE, "current_year_chosen", "sessions",
        detail=(
            f"`sessions.is_active` is 'no' on every row, so the current year was "
            f"taken from {reason}: {chosen.name}"
            + (f", term {term.name}" if term else "")
            + ". Confirm with the school before cutover."
        ),
    )
