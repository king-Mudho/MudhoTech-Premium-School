"""
Exams, papers and results — the largest body of real data in the live database.

1,085 results across 116 schedules. It is the thing with the most to lose in a
migration and the least ability to be re-entered, so this loader is the
strictest: a result whose paper or learner does not resolve is refused and
listed, never attached to a best guess.

Legacy's shape maps cleanly enough:

    exams            -> Exam        (one per session)
    exam_schedules   -> ExamPaper   (one per exam per teacher_subject)
    exam_results     -> ExamResult  (one per learner per paper)

with one wrinkle: `exam_schedules` points at `teacher_subjects`, not at a class
section and subject directly, so the paper's subject is whatever that allocation
happened to hold.
"""

from __future__ import annotations

from decimal import Decimal

from apps.examinations.models import Exam, ExamPaper, ExamResult
from apps.learners.models import Enrolment
from apps.schoolsettings.models import AcademicTerm

from .. import coercion
from ..context import MigrationContext
from ..models import Outcome, Severity
from ..registry import register
from .reference import FULL_YEAR_TERM

#: `exam_results.attendence varchar(10)` — the legacy present/absent flag.
_ABSENT = {"0", "absent", "a", "no", "n"}


@register(
    "examinations",
    depends_on=("reference", "people", "enrolment"),
    legacy_tables=("exams", "exam_schedules", "exam_results"),
    description="Exams, papers and 1,085 results.",
)
def load_examinations(ctx: MigrationContext) -> None:
    sessions_by_exam = _sessions_from_schedules(ctx)
    _exams(ctx, sessions_by_exam)
    _papers(ctx, _allocation_targets(ctx), sessions_by_exam)
    _results(ctx)


def _sessions_from_schedules(ctx: MigrationContext) -> dict[str, str]:
    """
    legacy exam id -> the session its schedules say it belongs to.

    `exams.sesion_id` is **0 on every exam in the live database** — the vendor's
    exam form never set it, so an exam is attached to no year at all. Its
    schedules do carry `session_id`, and they agree, so the year is recovered
    from the children rather than the parent.

    Without this the two live exams resolve to no year, all 116 schedules go
    with them, and all 1,085 results — the largest body of real data in the
    system — are silently dropped.
    """
    votes: dict[str, dict[str, int]] = {}
    for row in ctx.rows("exam_schedules"):
        session_id = row.get("session_id")
        if not session_id or session_id == "0":
            continue
        tally = votes.setdefault(str(row.get("exam_id")), {})
        tally[session_id] = tally.get(session_id, 0) + 1
    # The session most of an exam's papers were sat in.
    return {exam_id: max(tally, key=tally.get) for exam_id, tally in votes.items()}


def _allocation_targets(ctx: MigrationContext) -> dict[str, tuple[int, int]]:
    """
    legacy `teacher_subjects.id` -> (class section pk, subject pk).

    Read from the legacy row rather than from the migrated `SubjectAllocation`,
    on purpose. An allocation needs a teacher and is skipped when the legacy
    `teacher_id` points at deleted staff — but a *paper* needs only a class and
    a subject, and refusing one over a missing teacher would discard every mark
    on it. The marks are the thing that cannot be re-entered.
    """
    targets: dict[str, tuple[int, int]] = {}
    for row in ctx.rows("teacher_subjects"):
        class_section_pk = ctx.resolve("class_sections", row.get("class_section_id"))
        subject_pk = ctx.resolve("subjects", row.get("subject_id"))
        if class_section_pk is not None and subject_pk is not None:
            targets[str(row["id"])] = (class_section_pk, subject_pk)
    return targets


def _exams(ctx: MigrationContext, sessions_by_exam: dict[str, str]) -> None:
    table = "exams"
    for row in ctx.rows(table):
        pk = row["id"]
        name = coercion.text(row.get("name"), limit=200)
        if not name:
            ctx.record(table, pk, "examinations.Exam", Outcome.SKIPPED, "No name.")
            continue

        # Legacy misspells its own column: `sesion_id`, not `session_id`. It is
        # spelled that way in the schema, the model and every query.
        raw_session = row.get("sesion_id") or row.get("session_id")
        year_pk = ctx.resolve("sessions", raw_session)

        if year_pk is None:
            recovered = sessions_by_exam.get(str(pk))
            year_pk = ctx.resolve("sessions", recovered)
            if year_pk is not None:
                ctx.issue(
                    Severity.DEFECT, "exam_session_recovered", table, pk, "sesion_id",
                    f"sesion_id={raw_session} is not a session. Recovered "
                    f"session {recovered} from the exam's own schedules.",
                )

        if year_pk is None:
            ctx.issue(Severity.BLOCKER, "dangling_reference", table, pk, "sesion_id",
                      f"sesion_id={raw_session} does not resolve, and the exam has "
                      f"no schedules to recover a year from.")
            ctx.record(table, pk, "examinations.Exam", Outcome.SKIPPED, "No year.")
            continue

        term = _term_for(year_pk)
        if term is None:
            ctx.issue(Severity.BLOCKER, "no_term_for_year", table, pk,
                      detail="The year has no term to attach the exam to.")
            ctx.record(table, pk, "examinations.Exam", Outcome.SKIPPED, "No term.")
            continue

        exam, created = Exam.objects.get_or_create(
            academic_year_id=year_pk,
            term=term,
            name=name,
            defaults={
                "note": coercion.text(row.get("note")),
                # Legacy has no publish concept for exams; results were visible
                # the moment they were typed. Migrated exams arrive unpublished
                # so a school chooses when parents see them.
                "is_published": False,
                "is_active": ctx.coerce(
                    coercion.legacy_bool, row.get("is_active"),
                    table=table, pk=pk, field_name="is_active", default=True,
                ),
            },
        )
        ctx.remember(table, pk, exam)
        ctx.record(table, pk, exam, Outcome.CREATED if created else Outcome.UNCHANGED)


def _papers(
    ctx: MigrationContext,
    targets: dict[str, tuple[int, int]],
    sessions_by_exam: dict[str, str],
) -> None:
    table = "exam_schedules"
    for row in ctx.rows(table):
        pk = row["id"]
        exam_pk = ctx.resolve("exams", row.get("exam_id"))
        target = targets.get(str(row.get("teacher_subject_id")))

        if exam_pk is None:
            exam_pk = _reconstruct_exam(ctx, row, table, pk, sessions_by_exam)

        if exam_pk is None or target is None:
            ctx.issue(
                Severity.BLOCKER, "dangling_reference", table, pk,
                detail=(
                    f"exam_id={row.get('exam_id')} "
                    f"teacher_subject_id={row.get('teacher_subject_id')} — one does "
                    f"not resolve. Every result on this paper is lost with it."
                ),
            )
            ctx.record(table, pk, "examinations.ExamPaper", Outcome.SKIPPED,
                       "Exam or subject allocation missing.")
            continue

        class_section_pk, subject_pk = target

        total = ctx.coerce(
            coercion.money, row.get("full_marks"),
            table=table, pk=pk, field_name="full_marks", default=Decimal("100"),
        )
        pass_mark = ctx.coerce(
            coercion.money, row.get("passing_marks"),
            table=table, pk=pk, field_name="passing_marks", default=Decimal("0"),
        )
        if pass_mark > total:
            # BR-EXM-004 is a CHECK constraint here, so this cannot be carried
            # across as recorded — the row would be rejected. Clamped to the
            # full mark, and listed so the school can correct it.
            ctx.issue(
                Severity.DEFECT, "pass_mark_above_total", table, pk, "passing_marks",
                f"passing_marks={pass_mark} exceeds full_marks={total}. Legacy "
                f"validated neither; clamped to {total} to satisfy BR-EXM-004.",
            )
            pass_mark = total
        if total <= 0:
            ctx.issue(
                Severity.DEFECT, "full_marks_not_positive", table, pk, "full_marks",
                f"full_marks={total}; a paper out of nothing makes every "
                f"percentage undefined. Set to 100.",
            )
            total = Decimal("100")
            pass_mark = min(pass_mark, total)

        paper, created = ExamPaper.objects.get_or_create(
            exam_id=exam_pk,
            class_section_id=class_section_pk,
            subject_id=subject_pk,
            defaults={
                "date_of_exam": ctx.coerce(
                    coercion.legacy_date, row.get("date_of_exam"),
                    table=table, pk=pk, field_name="date_of_exam", default=None,
                ),
                "room": coercion.text(row.get("room_no"), limit=64),
                "full_marks": total,
                "pass_marks": pass_mark,
                "note": coercion.text(row.get("note")),
                "is_active": ctx.coerce(
                    coercion.legacy_bool, row.get("is_active"),
                    table=table, pk=pk, field_name="is_active", default=True,
                ),
            },
        )
        ctx.remember(table, pk, paper)
        ctx.record(table, pk, paper, Outcome.CREATED if created else Outcome.UNCHANGED)


def _term_for(year_pk: int):
    return (
        AcademicTerm.objects.filter(year_id=year_pk, name=FULL_YEAR_TERM).first()
        or AcademicTerm.objects.filter(year_id=year_pk).first()
    )


def _reconstruct_exam(ctx, row, table, pk, sessions_by_exam) -> int | None:
    """
    Stand an exam back up when the `exams` row it points at is gone.

    In the live database 5 of 116 schedules reference exams 1 and 2, which no
    longer exist — legacy deletes an exam without touching its schedules or its
    results, because there is not one foreign key in the schema.

    Discarding those schedules would discard the marks on them, and marks cannot
    be re-entered from anywhere. A clearly-labelled placeholder is created
    instead, so the figures survive attached to something a human can find and
    rename.
    """
    legacy_exam_id = str(row.get("exam_id") or "")
    if not legacy_exam_id or legacy_exam_id == "0":
        return None

    year_pk = ctx.resolve(
        "sessions", sessions_by_exam.get(legacy_exam_id) or row.get("session_id")
    )
    if year_pk is None:
        return None
    term = _term_for(year_pk)
    if term is None:
        return None

    exam, created = Exam.objects.get_or_create(
        academic_year_id=year_pk,
        term=term,
        name=f"Deleted exam {legacy_exam_id} (recovered)",
        defaults={
            "note": (
                "Reconstructed during migration. The legacy `exams` row was "
                "deleted while its schedules and results were left behind. "
                "Rename this once the school identifies which exam it was."
            ),
            "is_published": False,
        },
    )
    if created:
        ctx.issue(
            Severity.DEFECT, "exam_reconstructed", table, pk, "exam_id",
            f"exam_id={legacy_exam_id} no longer exists in `exams`; a placeholder "
            f"was created so its papers and marks are not lost.",
        )
        ctx.record("exams", f"deleted.{legacy_exam_id}", exam, Outcome.CREATED,
                   "Placeholder for a deleted legacy exam.")
    ctx.remember("exams", legacy_exam_id, exam)
    return exam.pk


def _results(ctx: MigrationContext) -> None:
    table = "exam_results"
    for row in ctx.rows(table):
        pk = row["id"]
        paper_pk = ctx.resolve("exam_schedules", row.get("exam_schedule_id"))
        if paper_pk is None:
            ctx.issue(Severity.BLOCKER, "dangling_reference", table, pk,
                      "exam_schedule_id",
                      f"exam_schedule_id={row.get('exam_schedule_id')} does not resolve.")
            ctx.record(table, pk, "examinations.ExamResult", Outcome.SKIPPED,
                       "No paper.")
            continue

        paper = ExamPaper.objects.select_related("exam").get(pk=paper_pk)

        # `exam_results.student_id` is the **learner**, not the enrolment — so
        # the enrolment has to be found by learner and the paper's year.
        learner_pk = ctx.resolve("students", row.get("student_id"))
        if learner_pk is None:
            ctx.issue(Severity.BLOCKER, "dangling_reference", table, pk, "student_id",
                      f"student_id={row.get('student_id')} was not migrated.")
            ctx.record(table, pk, "examinations.ExamResult", Outcome.SKIPPED,
                       "No learner.")
            continue

        enrolment = Enrolment.objects.filter(
            learner_id=learner_pk, academic_year_id=paper.exam.academic_year_id
        ).first()
        if enrolment is None:
            ctx.issue(
                Severity.BLOCKER, "result_without_enrolment", table, pk,
                detail=(
                    f"learner {row.get('student_id')} has a result for "
                    f"{paper.exam.academic_year_id} but no enrolment in that year. "
                    f"Legacy stores results against the learner, so nothing "
                    f"stopped a mark being entered for a child who left."
                ),
            )
            ctx.record(table, pk, "examinations.ExamResult", Outcome.SKIPPED,
                       "Learner not enrolled that year.")
            continue

        was_present = coercion.text(row.get("attendence")).lower() not in _ABSENT
        marks = ctx.coerce(
            coercion.money, row.get("get_marks"),
            table=table, pk=pk, field_name="get_marks", default=None,
        )

        if not was_present:
            # BR-EXM-006. Legacy wrote 0 for an absent learner, which is
            # indistinguishable from sitting the paper and scoring nothing —
            # and it dragged every class average down. Absent means no mark.
            if marks:
                ctx.issue(
                    Severity.DEFECT, "absent_with_marks", table, pk, "get_marks",
                    f"marked absent but carrying {marks}. Legacy defaulted absent "
                    f"learners to 0; the mark is dropped, not migrated as a zero.",
                )
            marks = None
        elif marks is not None and marks > paper.full_marks:
            # BR-EXM-003. `clean()` rejects this and there is no check
            # constraint, so it would migrate silently and corrupt every
            # percentage derived from it. Refused instead.
            ctx.issue(
                Severity.BLOCKER, "marks_above_full", table, pk, "get_marks",
                f"{marks} out of {paper.full_marks}. Legacy applied no upper "
                f"bound. Not migrated — the school must supply the real mark.",
            )
            ctx.record(table, pk, "examinations.ExamResult", Outcome.SKIPPED,
                       f"Mark {marks} exceeds the paper's full mark.")
            continue

        # BR-EXM-002: one mark per learner per paper. Legacy has no such
        # constraint, so a re-entered mark became a second row and every total
        # counted both. Overwriting silently here would pick one at random.
        standing = ExamResult.objects.filter(paper=paper, enrolment=enrolment).first()
        if standing is not None:
            if standing.marks_obtained != marks:
                ctx.issue(
                    Severity.DEFECT, "duplicate_result_conflicting", table, pk,
                    "get_marks",
                    f"this learner already has {standing.marks_obtained} for the "
                    f"paper and this row says {marks}. Legacy allowed both rows "
                    f"to stand and counted both. The later row wins; the earlier "
                    f"figure is recorded here.",
                )
            else:
                # Same mark twice. Harmless to the figure, but it is why the
                # migrated result count is lower than the legacy row count, and
                # somebody reconciling the two needs to see it.
                ctx.issue(
                    Severity.NOTICE, "duplicate_result_identical", table, pk,
                    "get_marks",
                    f"a second legacy row carrying the same mark ({marks}) for "
                    f"this learner and paper; collapsed into one.",
                )
            ExamResult.objects.filter(pk=standing.pk).update(
                marks_obtained=marks,
                was_present=was_present,
                note=coercion.text(row.get("note"), limit=250),
            )
            ctx.remember(table, pk, standing)
            ctx.record(table, pk, standing, Outcome.UPDATED,
                       "Second legacy row for the same learner and paper.")
            continue

        result = ExamResult.objects.create(
            paper=paper,
            enrolment=enrolment,
            marks_obtained=marks,
            was_present=was_present,
            note=coercion.text(row.get("note"), limit=250),
        )
        ctx.remember(table, pk, result)
        ctx.record(table, pk, result, Outcome.CREATED)
