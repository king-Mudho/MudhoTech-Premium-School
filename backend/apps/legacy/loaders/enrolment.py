"""
Enrolments and subject allocations — who is in which class, and who teaches it.

`student_session` is the hinge of the whole legacy schema. Fees, results and
attendance all reference it rather than the learner, so if these rows do not
land the money and the marks have nothing to attach to.
"""

from __future__ import annotations

from django.utils import timezone

from apps.academics.models import ClassSection, ClassTeacher, SubjectAllocation
from apps.learners.models import Enrolment

from .. import coercion
from ..context import MigrationContext
from ..models import Outcome, Severity
from ..registry import register


@register(
    "enrolment",
    depends_on=("reference", "people"),
    legacy_tables=("student_session", "teacher_subjects", "class_teacher"),
    description="Enrolments, subject allocations and class teachers.",
)
def load_enrolment(ctx: MigrationContext) -> None:
    _enrolments(ctx)
    _subject_allocations(ctx)
    _class_teachers(ctx)


def _enrolments(ctx: MigrationContext) -> None:
    table = "student_session"
    for row in ctx.rows(table):
        pk = row["id"]
        if ctx.already_migrated(table, pk, Enrolment):
            existing = Enrolment.objects.get(
                pk=ctx.already_migrated(table, pk, Enrolment)
            )
            ctx.remember(table, pk, existing)
            ctx.record(table, pk, "learners.Enrolment", Outcome.UNCHANGED)
            continue

        learner_pk = ctx.resolve("students", row.get("student_id"))
        year_pk = ctx.resolve("sessions", row.get("session_id"))
        if learner_pk is None or year_pk is None:
            ctx.issue(
                Severity.BLOCKER, "dangling_reference", table, pk,
                detail=(
                    f"student_id={row.get('student_id')} "
                    f"session_id={row.get('session_id')} — one does not resolve. "
                    f"Fees and results hanging off this row cannot be migrated."
                ),
            )
            ctx.record(table, pk, "learners.Enrolment", Outcome.SKIPPED,
                       "Learner or year missing.")
            continue

        class_section_pk = _class_section_for(ctx, row, table, pk)
        if class_section_pk is None:
            ctx.record(table, pk, "learners.Enrolment", Outcome.SKIPPED,
                       "Class section missing.")
            continue

        # BR-LRN-011: one enrolment per learner per year. Legacy has no such
        # constraint and does hold repeats — a learner moved between sections
        # mid-year gets a second row rather than an edit.
        duplicate = Enrolment.objects.filter(
            learner_id=learner_pk, academic_year_id=year_pk
        ).first()
        if duplicate is not None:
            ctx.issue(
                Severity.DEFECT, "repeat_enrolment", table, pk,
                detail=(
                    f"learner already enrolled for this year as enrolment "
                    f"{duplicate.pk}. Legacy allows several `student_session` "
                    f"rows per learner per session; the first is kept."
                ),
            )
            # Point at the surviving row, so fees on the discarded session still
            # find a home rather than being dropped.
            ctx.remember(table, pk, duplicate)
            ctx.record(table, pk, duplicate, Outcome.SKIPPED,
                       "Duplicate enrolment; mapped onto the first.")
            continue

        enrolment = Enrolment.objects.create(
            learner_id=learner_pk,
            academic_year_id=year_pk,
            class_section_id=class_section_pk,
            roll_no=coercion.text(row.get("roll_no"), limit=32),
            enrolled_on=ctx.coerce(
                coercion.legacy_date, row.get("created_at"),
                table=table, pk=pk, field_name="created_at",
                default=timezone.localdate(),
            ) or timezone.localdate(),
            is_active=ctx.coerce(
                coercion.legacy_bool, row.get("is_active"),
                table=table, pk=pk, field_name="is_active", default=True,
            ),
        )
        ctx.remember(table, pk, enrolment)
        ctx.record(table, pk, enrolment, Outcome.CREATED)


def _class_section_for(ctx, row, table, pk) -> int | None:
    """
    The class section for an enrolment.

    `student_session` carries `class_id` and `section_id` separately rather than
    a `class_section_id`, so the pair has to be looked up. When the school has
    the class but never made that class/section combination, the combination is
    created — refusing the enrolment would lose the learner's whole year over a
    missing lookup row.
    """
    class_pk = ctx.resolve("classes", row.get("class_id"))
    section_pk = ctx.resolve("sections", row.get("section_id"))
    if class_pk is None or section_pk is None:
        ctx.issue(
            Severity.BLOCKER, "dangling_reference", table, pk,
            detail=(
                f"class_id={row.get('class_id')} section_id={row.get('section_id')} "
                f"— no such class or section."
            ),
        )
        return None

    class_section = ClassSection.objects.filter(
        class_level_id=class_pk, section_id=section_pk
    ).first()
    if class_section is None:
        class_section = ClassSection.objects.create(
            class_level_id=class_pk, section_id=section_pk
        )
        ctx.issue(
            Severity.NOTICE, "class_section_created", table, pk,
            detail=(
                f"`class_sections` has no row for class {row.get('class_id')} / "
                f"section {row.get('section_id')}, but a learner is enrolled in "
                f"it. Created."
            ),
        )
    return class_section.pk


# ------------------------------------------------------------- who teaches what


def _subject_allocations(ctx: MigrationContext) -> None:
    table = "teacher_subjects"
    for row in ctx.rows(table):
        pk = row["id"]
        year_pk = ctx.resolve("sessions", row.get("session_id"))
        class_section_pk = ctx.resolve("class_sections", row.get("class_section_id"))
        subject_pk = ctx.resolve("subjects", row.get("subject_id"))
        # `SubjectAllocation.teacher` is a FK to **accounts.User**, not to
        # StaffProfile — the person who signs in, not the employment record.
        # `staff.user` is the map `people` builds when it creates them.
        teacher_pk = ctx.resolve("staff.user", row.get("teacher_id"))

        missing = [
            name
            for name, value in (
                ("session", year_pk),
                ("class_section", class_section_pk),
                ("subject", subject_pk),
            )
            if value is None
        ]
        if missing:
            ctx.issue(Severity.BLOCKER, "dangling_reference", table, pk,
                      detail=f"unresolved: {', '.join(missing)}")
            ctx.record(table, pk, "academics.SubjectAllocation", Outcome.SKIPPED,
                       f"Missing {', '.join(missing)}.")
            continue

        if teacher_pk is None:
            # `SubjectAllocation.teacher` is NOT NULL here: an allocation is a
            # named person's responsibility for a subject, and one with nobody
            # in it is not an allocation. Legacy's column is a bare int with no
            # constraint, so it points at deleted staff.
            #
            # This does **not** cost the exam papers: `examinations` reads the
            # class section and subject from the legacy `teacher_subjects` row
            # directly, so a paper and its results survive a missing teacher.
            ctx.issue(
                Severity.BLOCKER, "allocation_without_teacher", table, pk, "teacher_id",
                f"teacher_id={row.get('teacher_id')} does not resolve to a "
                f"migrated staff member; the allocation is not created.",
            )
            ctx.record(table, pk, "academics.SubjectAllocation", Outcome.SKIPPED,
                       "No teacher.")
            continue

        allocation, created = SubjectAllocation.objects.get_or_create(
            academic_year_id=year_pk,
            class_section_id=class_section_pk,
            subject_id=subject_pk,
            defaults={
                "teacher_id": teacher_pk,
                "note": coercion.text(row.get("description"), limit=200),
                "is_active": ctx.coerce(
                    coercion.legacy_bool, row.get("is_active"),
                    table=table, pk=pk, field_name="is_active", default=True,
                ),
            },
        )
        ctx.remember(table, pk, allocation)
        ctx.record(table, pk, allocation,
                   Outcome.CREATED if created else Outcome.UNCHANGED)


def _class_teachers(ctx: MigrationContext) -> None:
    """
    `class_teacher` has four columns and no session.

    So the same row means "class teacher of 3A" with no year attached — legacy
    simply overwrote it each year and lost the history. The allocation is
    attributed to the current academic year, and the loss is recorded rather
    than papered over.
    """
    table = "class_teacher"
    from apps.schoolsettings.models import AcademicYear

    current = AcademicYear.objects.filter(is_current=True).first()
    if current is None:
        current = AcademicYear.objects.order_by("-start_date").first()
    if current is None:
        return

    reported = False
    for row in ctx.rows(table):
        pk = row["id"]
        if not reported:
            ctx.issue(
                Severity.DEFECT, "class_teacher_has_no_year", table,
                detail=(
                    "`class_teacher` carries no session column, so legacy kept "
                    f"only the latest assignment. All rows are attributed to "
                    f"{current.name}; earlier years' class teachers are not "
                    f"recoverable from this data."
                ),
            )
            reported = True

        class_pk = ctx.resolve("classes", row.get("class_id"))
        section_pk = ctx.resolve("sections", row.get("section_id"))
        teacher_pk = ctx.resolve("staff.user", row.get("staff_id"))
        if None in (class_pk, section_pk, teacher_pk):
            ctx.issue(Severity.NOTICE, "dangling_reference", table, pk,
                      detail="class, section or staff does not resolve.")
            ctx.record(table, pk, "academics.ClassTeacher", Outcome.SKIPPED,
                       "Unresolved reference.")
            continue

        class_section = ClassSection.objects.filter(
            class_level_id=class_pk, section_id=section_pk
        ).first()
        if class_section is None:
            ctx.record(table, pk, "academics.ClassTeacher", Outcome.SKIPPED,
                       "No such class section.")
            continue

        obj, created = ClassTeacher.objects.get_or_create(
            academic_year=current,
            class_section=class_section,
            teacher_id=teacher_pk,
        )
        ctx.remember(table, pk, obj)
        ctx.record(table, pk, obj, Outcome.CREATED if created else Outcome.UNCHANGED)
