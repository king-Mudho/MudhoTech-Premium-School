"""
Reference data: the scaffolding everything else hangs off.

Nothing here is interesting on its own. It is all lookup tables — years,
classes, sections, subjects, departments, fee types — and it exists because the
rows that *are* interesting point at it.
"""

from __future__ import annotations

import re
from datetime import date

from apps.academics.models import ClassLevel, ClassSection, Section, Subject, SubjectType
from apps.billing.models import FeeCategory, FeeType
from apps.learners.models import LearnerCategory
from apps.schoolsettings.models import AcademicTerm, AcademicYear
from apps.staff.models import Department, Designation

from .. import coercion
from ..context import MigrationContext
from ..models import Outcome, Severity
from ..registry import register

#: Legacy has no terms table at all — `fee_session_groups` ties fees to a
#: *session*, and exams to a session. The rebuilt schema requires a term on
#: every invoice and exam, so each migrated year gets one synthetic term
#: covering it. Splitting a year into three retrospectively would mean inventing
#: dates the legacy system never held.
FULL_YEAR_TERM = "Full Year (migrated)"


def _year_dates(name: str) -> tuple[date, date]:
    """
    Start and end dates for a legacy `sessions.session` label.

    Legacy stores a year as free text, and the vendor's own seed data uses two
    shapes: "2025" and "2025-26" — a four-digit start with a **two-digit** end.
    Reading "2025-26" as a single year would silently collapse a two-year
    session into one, so the short suffix is expanded against the start's
    century.

    A school year is assumed to run January to December, which is what
    Zimbabwe's does and what `sch_settings.start_month` holds.
    """
    match = re.search(r"(\d{4})\s*(?:[-/]\s*(\d{2,4}))?", name)
    if not match:
        raise coercion.Uncoercible("unreadable_session", name, "no year in the label")

    start_year = int(match.group(1))
    suffix = match.group(2)
    if suffix is None:
        end_year = start_year
    elif len(suffix) == 2:
        end_year = (start_year // 100) * 100 + int(suffix)
        if end_year < start_year:  # "1999-00"
            end_year += 100
    else:
        end_year = int(suffix)

    if end_year < start_year:
        raise coercion.Uncoercible("unreadable_session", name, "ends before it starts")
    return date(start_year, 1, 1), date(end_year, 12, 31)


@register(
    "reference",
    legacy_tables=(
        "sessions",
        "classes",
        "sections",
        "class_sections",
        "subjects",
        "department",
        "staff_designation",
        "categories",
        "feecategory",
        "feetype",
    ),
    description="Years, classes, sections, subjects, departments, fee types.",
)
def load_reference(ctx: MigrationContext) -> None:
    _years(ctx)
    _classes(ctx)
    _sections(ctx)
    _class_sections(ctx)
    _subjects(ctx)
    _departments(ctx)
    _designations(ctx)
    _learner_categories(ctx)
    _fee_types(ctx)


# --------------------------------------------------------------------- years


def _years(ctx: MigrationContext) -> None:
    table = "sessions"
    for row in ctx.rows(table):
        pk = row["id"]
        name = coercion.text(row.get("session"), limit=32)
        if not name:
            ctx.issue(Severity.BLOCKER, "empty_session_name", table, pk, "session")
            ctx.record(table, pk, "schoolsettings.AcademicYear", Outcome.SKIPPED,
                       "The session has no name.")
            continue

        try:
            start, end = _year_dates(name)
        except coercion.Uncoercible as exc:
            ctx.issue(Severity.BLOCKER, exc.code, table, pk, "session", str(exc))
            ctx.record(table, pk, "schoolsettings.AcademicYear", Outcome.SKIPPED,
                       "Could not derive dates from the session label.")
            continue

        year, created = AcademicYear.objects.get_or_create(
            name=name, defaults={"start_date": start, "end_date": end}
        )
        ctx.remember(table, pk, year)
        ctx.record(table, pk, year, Outcome.CREATED if created else Outcome.UNCHANGED)

        # Every year needs the synthetic term, or nothing financial can attach.
        # `uniq_term_sequence_per_year` means sequence 1 is not free if a real
        # Term 1 already exists for this year, so take the next one.
        if not AcademicTerm.objects.filter(year=year, name=FULL_YEAR_TERM).exists():
            taken = set(
                AcademicTerm.objects.filter(year=year).values_list("sequence", flat=True)
            )
            sequence = next(n for n in range(1, 100) if n not in taken)
            AcademicTerm.objects.create(
                year=year,
                name=FULL_YEAR_TERM,
                sequence=sequence,
                start_date=start,
                end_date=end,
            )


# ------------------------------------------------------------------- classes


def _classes(ctx: MigrationContext) -> None:
    table = "classes"
    for index, row in enumerate(ctx.rows(table), start=1):
        pk = row["id"]
        name = coercion.text(row.get("class"), limit=64)
        if not name:
            ctx.record(table, pk, "academics.ClassLevel", Outcome.SKIPPED, "No name.")
            ctx.issue(Severity.BLOCKER, "empty_class_name", table, pk, "class")
            continue
        level, created = ClassLevel.objects.get_or_create(
            name=name,
            defaults={
                # Legacy has no ordering column, so dump order stands in. It is
                # usually creation order, which is usually ascending by form.
                "sequence": index,
                "is_active": ctx.coerce(
                    coercion.legacy_bool, row.get("is_active"),
                    table=table, pk=pk, field_name="is_active", default=True,
                ),
            },
        )
        ctx.remember(table, pk, level)
        ctx.record(table, pk, level, Outcome.CREATED if created else Outcome.UNCHANGED)


def _sections(ctx: MigrationContext) -> None:
    table = "sections"
    for row in ctx.rows(table):
        pk = row["id"]
        name = coercion.text(row.get("section"), limit=64)
        if not name:
            ctx.record(table, pk, "academics.Section", Outcome.SKIPPED, "No name.")
            continue
        section, created = Section.objects.get_or_create(
            name=name,
            defaults={
                "is_active": ctx.coerce(
                    coercion.legacy_bool, row.get("is_active"),
                    table=table, pk=pk, field_name="is_active", default=True,
                )
            },
        )
        ctx.remember(table, pk, section)
        ctx.record(table, pk, section, Outcome.CREATED if created else Outcome.UNCHANGED)


def _class_sections(ctx: MigrationContext) -> None:
    table = "class_sections"
    for row in ctx.rows(table):
        pk = row["id"]
        level_pk = ctx.resolve("classes", row.get("class_id"))
        section_pk = ctx.resolve("sections", row.get("section_id"))
        if level_pk is None or section_pk is None:
            ctx.issue(
                Severity.BLOCKER, "dangling_reference", table, pk,
                detail=(
                    f"class_id={row.get('class_id')} section_id={row.get('section_id')} "
                    f"— one of them does not exist. Legacy has no foreign keys."
                ),
            )
            ctx.record(table, pk, "academics.ClassSection", Outcome.SKIPPED,
                       "Class or section missing.")
            continue

        class_section, created = ClassSection.objects.get_or_create(
            class_level_id=level_pk,
            section_id=section_pk,
            defaults={
                "is_active": ctx.coerce(
                    coercion.legacy_bool, row.get("is_active"),
                    table=table, pk=pk, field_name="is_active", default=True,
                )
            },
        )
        ctx.remember(table, pk, class_section)
        ctx.record(table, pk, class_section,
                   Outcome.CREATED if created else Outcome.UNCHANGED)


# ------------------------------------------------------------------ subjects

#: Legacy `subjects.type` is free text: "Theory", "Practical", and blanks.
_SUBJECT_TYPES = {
    "theory": SubjectType.THEORY,
    "practical": SubjectType.PRACTICAL,
}


def _subjects(ctx: MigrationContext) -> None:
    table = "subjects"
    for row in ctx.rows(table):
        pk = row["id"]
        name = coercion.text(row.get("name"), limit=128)
        if not name:
            ctx.record(table, pk, "academics.Subject", Outcome.SKIPPED, "No name.")
            continue
        raw_type = coercion.text(row.get("type")).lower()
        subject_type = _SUBJECT_TYPES.get(raw_type, SubjectType.THEORY)
        if raw_type and raw_type not in _SUBJECT_TYPES:
            ctx.issue(Severity.NOTICE, "unknown_subject_type", table, pk, "type",
                      f"{raw_type!r} is not a known type; recorded as theory.")

        subject, created = Subject.objects.get_or_create(
            name=name,
            defaults={
                "code": coercion.text(row.get("code"), limit=32),
                "subject_type": subject_type,
                "is_active": ctx.coerce(
                    coercion.legacy_bool, row.get("is_active"),
                    table=table, pk=pk, field_name="is_active", default=True,
                ),
            },
        )
        ctx.remember(table, pk, subject)
        ctx.record(table, pk, subject, Outcome.CREATED if created else Outcome.UNCHANGED)


# --------------------------------------------------------- staff scaffolding


def _departments(ctx: MigrationContext) -> None:
    table = "department"
    for row in ctx.rows(table):
        pk = row["id"]
        name = coercion.text(row.get("department_name"), limit=200)
        if not name:
            ctx.record(table, pk, "staff.Department", Outcome.SKIPPED, "No name.")
            continue
        obj, created = Department.objects.get_or_create(name=name)
        ctx.remember(table, pk, obj)
        ctx.record(table, pk, obj, Outcome.CREATED if created else Outcome.UNCHANGED)


def _designations(ctx: MigrationContext) -> None:
    table = "staff_designation"
    for row in ctx.rows(table):
        pk = row["id"]
        name = coercion.text(row.get("designation"), limit=200)
        if not name:
            ctx.record(table, pk, "staff.Designation", Outcome.SKIPPED, "No name.")
            continue
        obj, created = Designation.objects.get_or_create(name=name)
        ctx.remember(table, pk, obj)
        ctx.record(table, pk, obj, Outcome.CREATED if created else Outcome.UNCHANGED)


def _learner_categories(ctx: MigrationContext) -> None:
    table = "categories"
    for row in ctx.rows(table):
        pk = row["id"]
        name = coercion.text(row.get("category"), limit=100)
        if not name:
            ctx.record(table, pk, "learners.LearnerCategory", Outcome.SKIPPED, "No name.")
            continue
        obj, created = LearnerCategory.objects.get_or_create(name=name)
        ctx.remember(table, pk, obj)
        ctx.record(table, pk, obj, Outcome.CREATED if created else Outcome.UNCHANGED)


# ------------------------------------------------------------------ fee types

#: Where a fee type lands when legacy's `feecategory_id` points at nothing —
#: which it does on most rows, because the vendor's fee screens never set it.
UNCATEGORISED_FEES = "Uncategorised (migrated)"


def _fee_types(ctx: MigrationContext) -> None:
    categories = _fee_categories(ctx)

    table = "feetype"
    fallback = None
    for row in ctx.rows(table):
        pk = row["id"]
        name = coercion.text(row.get("type"), limit=100)
        if not name:
            ctx.record(table, pk, "billing.FeeType", Outcome.SKIPPED, "No name.")
            continue

        category_pk = categories.get(str(row.get("feecategory_id")))
        if category_pk is None:
            if fallback is None:
                fallback, _ = FeeCategory.objects.get_or_create(name=UNCATEGORISED_FEES)
            category_pk = fallback.pk
            ctx.issue(
                Severity.NOTICE, "fee_type_uncategorised", table, pk, "feecategory_id",
                f"feecategory_id={row.get('feecategory_id')} resolves to nothing.",
            )

        fee_type, created = FeeType.objects.get_or_create(
            name=name,
            defaults={
                "category_id": category_pk,
                "code": coercion.text(row.get("code"), limit=32),
                "description": coercion.text(row.get("description")),
                "is_active": ctx.coerce(
                    coercion.legacy_bool, row.get("is_active"),
                    table=table, pk=pk, field_name="is_active", default=True,
                ),
            },
        )
        ctx.remember(table, pk, fee_type)
        ctx.record(table, pk, fee_type, Outcome.CREATED if created else Outcome.UNCHANGED)


def _fee_categories(ctx: MigrationContext) -> dict[str, int]:
    table = "feecategory"
    mapping: dict[str, int] = {}
    for row in ctx.rows(table):
        pk = row["id"]
        name = coercion.text(row.get("name") or row.get("category"), limit=100)
        if not name:
            ctx.record(table, pk, "billing.FeeCategory", Outcome.SKIPPED, "No name.")
            continue
        obj, created = FeeCategory.objects.get_or_create(name=name)
        mapping[str(pk)] = obj.pk
        ctx.remember(table, pk, obj)
        ctx.record(table, pk, obj, Outcome.CREATED if created else Outcome.UNCHANGED)
    return mapping
