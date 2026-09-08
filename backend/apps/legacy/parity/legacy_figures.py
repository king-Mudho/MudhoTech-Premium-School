"""
What the legacy screens actually printed — bugs faithfully included.

This module is deliberately *not* a correct implementation. Every function here
reproduces one legacy code path exactly as written, because the question parity
answers is "what number did the bursar see last term", not "what number should
they have seen".

Where legacy has two implementations of the same figure — and for outstanding
fees it does, under two names, in one model file — both are reproduced, because
the divergence between them is itself a finding.

Each function names the legacy file and line it mirrors. If you find yourself
wanting to fix one, don't: that is what `rebuilt_figures.py` is for.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from .. import coercion

ZERO = Decimal("0")


def _d(value) -> Decimal:
    """Legacy's `floatval()`, but decimal — a float would add its own noise."""
    try:
        return coercion.money(value, default=ZERO)
    except coercion.Uncoercible:
        return ZERO


@dataclass
class LegacyTables:
    """The tables the fee screens read, indexed the way they join them."""

    students: dict[str, dict] = field(default_factory=dict)
    student_session: dict[str, dict] = field(default_factory=dict)
    classes: dict[str, dict] = field(default_factory=dict)
    sections: dict[str, dict] = field(default_factory=dict)
    fee_groups: dict[str, dict] = field(default_factory=dict)
    fee_session_groups: dict[str, dict] = field(default_factory=dict)
    fee_groups_feetype: dict[str, dict] = field(default_factory=dict)
    student_fees_master: dict[str, dict] = field(default_factory=dict)
    deposits: list[dict] = field(default_factory=list)
    exam_results: list[dict] = field(default_factory=list)
    exam_schedules: dict[str, dict] = field(default_factory=dict)
    teacher_subjects: dict[str, dict] = field(default_factory=dict)
    journal: list[dict] = field(default_factory=list)
    cashbook: list[dict] = field(default_factory=list)

    @classmethod
    def from_source(cls, source) -> "LegacyTables":
        def keyed(table):
            if table not in source.tables():
                return {}
            return {row["id"]: row for row in source.rows(table)}

        def listed(table):
            return list(source.rows(table)) if table in source.tables() else []

        return cls(
            students=keyed("students"),
            student_session=keyed("student_session"),
            classes=keyed("classes"),
            sections=keyed("sections"),
            fee_groups=keyed("fee_groups"),
            fee_session_groups=keyed("fee_session_groups"),
            fee_groups_feetype=keyed("fee_groups_feetype"),
            student_fees_master=keyed("student_fees_master"),
            deposits=listed("student_fees_deposite"),
            exam_results=listed("exam_results"),
            exam_schedules=keyed("exam_schedules"),
            teacher_subjects=keyed("teacher_subjects"),
            journal=listed("journal"),
            cashbook=listed("cashbook"),
        )


# ---------------------------------------------------------------- the money


def paid_as_the_outstanding_report_saw_it(deposit: dict) -> Decimal:
    """
    `Studentfeemaster_model::get_outstanding_fees()`, line 80:

        $amount_detail = json_decode($row['amount_detail'], true);
        $paid_amount = isset($amount_detail['amount']) ? floatval(...) : 0;

    Payments are nested one level down, under `"1"`, `"2"` and so on, so
    `$amount_detail['amount']` is **never** set and `$paid_amount` is **always
    zero**. Every learner appeared to owe the whole fee no matter what they had
    paid. BR-BIL-004.

    Reproduced literally, which is why this function looks like it does nothing.
    """
    try:
        detail = json.loads(deposit.get("amount_detail") or "{}")
    except (TypeError, ValueError):
        return ZERO
    if not isinstance(detail, dict):
        return ZERO
    return _d(detail.get("amount")) if "amount" in detail else ZERO


def paid_as_the_other_outstanding_report_saw_it(deposit: dict) -> Decimal:
    """
    `Studentfeemaster_model::outstandingFees()`, line 527 — the *other* one.

    Same model file, same purpose, different name, and it walks the numbered
    keys with `JSON_EXTRACT(..., CONCAT('$."', numbers.n, '"'))` for n in 0..9.
    So this one reads the payments correctly.

    ★ Two functions in one file computing the same figure and disagreeing. That
    is not a subtlety of the migration — it is a property of the legacy system,
    and it means the school has been shown two different debtor lists depending
    on which menu item was clicked.

    Note the `0..9` ceiling: a learner with an eleventh payment on one deposit
    row is silently truncated even by the correct implementation.
    """
    try:
        detail = json.loads(deposit.get("amount_detail") or "{}")
    except (TypeError, ValueError):
        return ZERO
    if not isinstance(detail, dict):
        return ZERO
    return sum(
        (
            _d(entry.get("amount"))
            for key, entry in detail.items()
            if key in {str(n) for n in range(10)} and isinstance(entry, dict)
        ),
        ZERO,
    )


def all_payment_entries(deposit: dict) -> list[dict]:
    """Every entry, with no key ceiling — what the money actually was."""
    try:
        return coercion.payment_detail(deposit.get("amount_detail"))
    except coercion.Uncoercible:
        return []


def total_received(tables: LegacyTables, *, reader) -> Decimal:
    """The school's total takings, as one of the readers above computed them."""
    return sum((reader(deposit) for deposit in tables.deposits), ZERO)


def charge_for_invoice(tables: LegacyTables, master: dict) -> Decimal:
    """
    What a learner was charged.

    `student_fees_master.amount` is the column for it and is **`0.00` on all 95
    live rows** — never written. Every legacy screen re-derived the figure from
    `fee_groups_feetype` instead, so that is what is reproduced: the sum of the
    fee group's priced types.
    """
    stored = _d(master.get("amount"))
    if stored > ZERO:
        return stored
    group_id = str(master.get("fee_session_group_id") or "")
    return sum(
        (
            _d(row.get("amount"))
            for row in tables.fee_groups_feetype.values()
            if str(row.get("fee_session_group_id")) == group_id
        ),
        ZERO,
    )


def outstanding_by_learner(tables: LegacyTables, *, reader) -> dict[str, Decimal]:
    """
    Legacy's debtor list, keyed by `students.id`.

    Deposits whose `student_fees_master_id` no longer resolves are **dropped**,
    because legacy's INNER JOIN drops them too — that is $3,735 of receipts the
    school's own report never showed either.
    """
    charged: dict[str, Decimal] = defaultdict(lambda: ZERO)
    paid: dict[str, Decimal] = defaultdict(lambda: ZERO)

    for master in tables.student_fees_master.values():
        learner_id = _learner_for_master(tables, master)
        if learner_id is None:
            continue
        charged[learner_id] += charge_for_invoice(tables, master)

    for deposit in tables.deposits:
        master = tables.student_fees_master.get(
            str(deposit.get("student_fees_master_id"))
        )
        if master is None:
            continue
        learner_id = _learner_for_master(tables, master)
        if learner_id is None:
            continue
        paid[learner_id] += reader(deposit)

    return {
        learner_id: charged[learner_id] - paid.get(learner_id, ZERO)
        for learner_id in charged
    }


def _learner_for_master(tables: LegacyTables, master: dict) -> str | None:
    enrolment = tables.student_session.get(str(master.get("student_session_id")))
    if enrolment is None:
        return None
    student_id = str(enrolment.get("student_id") or "")
    return student_id if student_id in tables.students else None


def unattributable_receipts(tables: LegacyTables) -> tuple[int, Decimal]:
    """
    Deposits pointing at a `student_fees_master` that no longer exists.

    Legacy deletes an invoice and leaves its receipts behind — there is not one
    foreign key in 177 tables. This money is in the till and on no report.
    """
    rows = 0
    total = ZERO
    for deposit in tables.deposits:
        if str(deposit.get("student_fees_master_id")) in tables.student_fees_master:
            continue
        rows += 1
        total += sum(
            (_d(entry.get("amount")) for entry in all_payment_entries(deposit)), ZERO
        )
    return rows, total


def receipt_number_collisions(tables: LegacyTables) -> dict[str, int]:
    """
    Receipt numbers issued more than once.

    BR-BIL-002: legacy built them as `"REC" + sprintf('%04s', COUNT(*) + 1)` — a
    COUNT, not a MAX — so deleting any deposit made the next receipt reuse a
    number that was already on a parent's copy.
    """
    seen: dict[str, int] = defaultdict(int)
    for deposit in tables.deposits:
        number = coercion.text(deposit.get("receipt"))
        if number:
            seen[number] += 1
    return {number: count for number, count in seen.items() if count > 1}


# ----------------------------------------------------------------- the marks


def paper_identity(tables: LegacyTables, schedule: dict) -> tuple | None:
    """
    What actually identifies a paper: (exam, class section, subject).

    **Not** the `exam_schedules` row. `teacher_subjects` carries the class and
    subject, and two allocations can name the same pair — a subject with two
    teachers in one class — so two schedules describe one paper.

    ★ In the live data that is exactly what happened, twice: schedules for
    (exam 3, class 1, subject 27) and (exam 3, class 3, subject 20) are each
    scheduled **twice**, and 39 learners hold a mark on both. Legacy counted
    both in every average.
    """
    allocation = tables.teacher_subjects.get(str(schedule.get("teacher_subject_id")))
    if allocation is None:
        return None
    return (
        str(schedule.get("exam_id")),
        str(allocation.get("class_section_id")),
        str(allocation.get("subject_id")),
    )


def results_by_learner_and_paper(tables: LegacyTables) -> dict[tuple, list]:
    """
    Every mark, keyed by (student_id, exam, class section, subject).

    A list, not a value: legacy has no unique constraint at this grain — nor at
    any other — so a learner can hold two marks for one paper and both counted
    in every average (BR-EXM-002).

    Keyed on the *paper*, not the schedule, because that is the grain the
    rebuilt `ExamPaper` is unique on. Keying on the schedule finds nothing and
    makes a real 39-row collapse look like data going missing.
    """
    marks: dict[tuple, list] = defaultdict(list)
    for row in tables.exam_results:
        schedule = tables.exam_schedules.get(str(row.get("exam_schedule_id")))
        if schedule is None:
            continue
        identity = paper_identity(tables, schedule)
        if identity is None:
            continue
        marks[(str(row.get("student_id")),) + identity].append(row)
    return marks


def papers_scheduled_more_than_once(tables: LegacyTables) -> dict[tuple, list]:
    """Papers with two or more `exam_schedules` rows describing them."""
    schedules: dict[tuple, list] = defaultdict(list)
    for schedule in tables.exam_schedules.values():
        identity = paper_identity(tables, schedule)
        if identity is not None:
            schedules[identity].append(schedule)
    return {key: rows for key, rows in schedules.items() if len(rows) > 1}


def average_mark_as_legacy_computed_it(tables: LegacyTables) -> Decimal | None:
    """
    The class average, legacy's way.

    Two defects compound here:

    * an absent learner was stored as `get_marks = 0` and counted, pulling the
      average down (BR-EXM-006);
    * a duplicate row was counted twice (BR-EXM-002).

    Both are reproduced, because both were in the number the school saw.
    """
    marks = [_d(row.get("get_marks")) for row in tables.exam_results]
    if not marks:
        return None
    return sum(marks, ZERO) / Decimal(len(marks))


def duplicate_results(tables: LegacyTables) -> dict[tuple, list]:
    """Learner/paper pairs holding more than one mark."""
    return {
        key: rows
        for key, rows in results_by_learner_and_paper(tables).items()
        if len(rows) > 1
    }


def marks_above_the_paper_total(tables: LegacyTables) -> list[dict]:
    """
    Marks legacy accepted that exceed the paper's full mark.

    BR-EXM-003: there was no upper bound anywhere, so 150/100 was stored and
    every percentage derived from it was wrong.
    """
    over = []
    for row in tables.exam_results:
        paper = tables.exam_schedules.get(str(row.get("exam_schedule_id")))
        if paper is None:
            continue
        full = _d(paper.get("full_marks"))
        if full > ZERO and _d(row.get("get_marks")) > full:
            over.append(row)
    return over


# --------------------------------------------------------------- the ledger


def ledger_totals(tables: LegacyTables) -> dict[str, int]:
    """
    What the general ledger holds.

    Live: `journal` 0, `cashbook` 0, against 50 configured accounts and 127
    deposits. There is nothing here to compare a trial balance against, which is
    itself the parity result for the whole of Finance.
    """
    return {"journal": len(tables.journal), "cashbook": len(tables.cashbook)}
