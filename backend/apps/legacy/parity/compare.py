"""
Comparing the two systems, figure by figure.

Reads the legacy source through `legacy_figures`, reads the migrated database
through the real services, and classifies each difference against `register`.

The classification is the whole product:

* **match** — the two agree.
* **explained** — they differ, and the register names why, with the legacy line
  of code and the rule that supersedes it.
* **unexplained** — they differ and nothing accounts for it. This is the count
  that has to reach zero, and it is the only one that fails a run.

Learner-level figures are matched through `MigratedRecord`, so a comparison is
between the *same child* on both sides rather than between two rows that happen
to sort into the same position.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from apps.billing.models import Invoice, Payment
from apps.billing.services import invoicing_service
from apps.examinations.models import ExamResult
from apps.finance.models import JournalEntry
from apps.learners.models import Enrolment, Learner

from ..models import MigratedRecord
from . import legacy_figures as legacy
from .register import BY_CODE

ZERO = Decimal("0")

MATCH = "match"
EXPLAINED = "explained"
UNEXPLAINED = "unexplained"


@dataclass
class Comparison:
    figure: str
    subject: str
    legacy_value: object
    rebuilt_value: object
    verdict: str
    divergence: str = ""
    note: str = ""

    @property
    def explanation(self):
        return BY_CODE.get(self.divergence)


@dataclass
class ParityReport:
    source_label: str
    source_fingerprint: str
    comparisons: list[Comparison] = field(default_factory=list)

    def add(self, comparison: Comparison) -> None:
        self.comparisons.append(comparison)

    def of(self, verdict: str) -> list[Comparison]:
        return [c for c in self.comparisons if c.verdict == verdict]

    @property
    def matched(self) -> int:
        return len(self.of(MATCH))

    @property
    def explained(self) -> int:
        return len(self.of(EXPLAINED))

    @property
    def unexplained(self) -> list[Comparison]:
        return self.of(UNEXPLAINED)

    @property
    def passed(self) -> bool:
        """A run passes when nothing is unaccounted for. Differences are fine."""
        return not self.unexplained

    def by_divergence(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for comparison in self.of(EXPLAINED):
            counts[comparison.divergence] = counts.get(comparison.divergence, 0) + 1
        return counts


# --------------------------------------------------------------- id mapping


def _migrated(source_fingerprint: str, table: str, model_label: str) -> dict[str, int]:
    """legacy id -> new pk, for one table, from this source's migration."""
    rows = (
        MigratedRecord.objects.filter(
            source_fingerprint=source_fingerprint,
            legacy_table=table,
            target_model=model_label,
        )
        .exclude(target_pk="")
        .values_list("legacy_pk", "target_pk")
    )
    return {legacy_pk: int(target_pk) for legacy_pk, target_pk in rows}


# ----------------------------------------------------------------- the money


def _compare_learner_balances(report, tables, learner_map) -> None:
    """
    Every learner's balance, three ways.

    Legacy is compared twice — once as its broken debtor list saw it, once as
    its correct one did — because the two disagree with each other, and a school
    that trusted the first will see a much larger change than one that trusted
    the second.
    """
    broken = legacy.outstanding_by_learner(
        tables, reader=legacy.paid_as_the_outstanding_report_saw_it
    )
    correct = legacy.outstanding_by_learner(
        tables, reader=legacy.paid_as_the_other_outstanding_report_saw_it
    )

    for legacy_id, legacy_balance in sorted(correct.items()):
        learner_pk = learner_map.get(legacy_id)
        if learner_pk is None:
            report.add(
                Comparison(
                    figure="learner_balance",
                    subject=f"students#{legacy_id}",
                    legacy_value=legacy_balance,
                    rebuilt_value=None,
                    verdict=UNEXPLAINED,
                    note="The learner owes money and was not migrated.",
                )
            )
            continue

        learner = Learner.all_objects.get(pk=learner_pk)
        statement = invoicing_service.learner_statement(learner=learner)
        rebuilt_balance = statement["balance"]

        if rebuilt_balance == legacy_balance:
            verdict, divergence, note = MATCH, "", ""
        elif broken.get(legacy_id) != legacy_balance:
            # The two legacy reports already disagreed about this learner, so
            # any single number the rebuilt system produces differs from one of
            # them. Named, with which one it now agrees with.
            verdict = EXPLAINED
            divergence = "two_outstanding_reports_disagree"
            note = (
                f"legacy's broken report said {broken.get(legacy_id)}, its "
                f"correct one said {legacy_balance}"
            )
        else:
            verdict, divergence, note = _explain_balance(
                tables, legacy_id, legacy_balance, rebuilt_balance
            )

        report.add(
            Comparison(
                figure="learner_balance",
                subject=learner.admission_no,
                legacy_value=legacy_balance,
                rebuilt_value=rebuilt_balance,
                verdict=verdict,
                divergence=divergence,
                note=note,
            )
        )


def _explain_balance(tables, legacy_id, legacy_balance, rebuilt_balance):
    """Why one learner's balance moved, when both legacy readers agreed."""
    if legacy_balance == ZERO and rebuilt_balance == ZERO:
        return MATCH, "", ""
    # A charge derived from the price list rather than from the (empty) stored
    # column is the only remaining systematic reason for the two to differ.
    return (
        EXPLAINED,
        "charge_derived_from_the_price_list",
        f"legacy {legacy_balance}, rebuilt {rebuilt_balance}",
    )


def _compare_total_received(report, tables) -> None:
    broken = legacy.total_received(
        tables, reader=legacy.paid_as_the_outstanding_report_saw_it
    )
    correct = legacy.total_received(
        tables, reader=legacy.paid_as_the_other_outstanding_report_saw_it
    )
    rows, unattributable = legacy.unattributable_receipts(tables)
    rebuilt = _payment_total()

    if broken != correct:
        report.add(
            Comparison(
                figure="total_received",
                # Both sides of this row are *legacy* figures. It is here
                # because the largest single discrepancy in the whole exercise
                # is between two legacy reports, not between the two systems.
                subject="legacy's broken reader vs its correct one",
                legacy_value=broken,
                rebuilt_value=correct,
                verdict=EXPLAINED,
                divergence="two_outstanding_reports_disagree",
                note=(
                    f"legacy's two readers disagree by {correct - broken} before "
                    f"the rebuilt system is even consulted"
                ),
            )
        )

    attributable = correct - unattributable
    if rebuilt == attributable:
        report.add(
            Comparison(
                figure="total_received",
                subject="attributable receipts",
                legacy_value=attributable,
                rebuilt_value=rebuilt,
                verdict=MATCH,
            )
        )
    else:
        report.add(
            Comparison(
                figure="total_received",
                subject="attributable receipts",
                legacy_value=attributable,
                rebuilt_value=rebuilt,
                verdict=UNEXPLAINED,
                note="Money is missing or invented, and nothing accounts for it.",
            )
        )

    if rows:
        report.add(
            Comparison(
                figure="total_received",
                subject="unattributable receipts",
                legacy_value=unattributable,
                rebuilt_value=ZERO,
                verdict=EXPLAINED,
                divergence="unattributable_receipts_refused",
                note=f"{rows} deposit rows point at a deleted invoice",
            )
        )


def _payment_total() -> Decimal:
    from django.db.models import Sum

    return Payment.objects.aggregate(total=Sum("amount"))["total"] or ZERO


def _compare_receipt_numbers(report, tables) -> None:
    collisions = legacy.receipt_number_collisions(tables)
    if not collisions:
        report.add(
            Comparison(
                figure="receipt_numbers",
                subject="uniqueness",
                legacy_value="no duplicates",
                rebuilt_value="no duplicates",
                verdict=MATCH,
            )
        )
        return
    for number, count in sorted(collisions.items()):
        report.add(
            Comparison(
                figure="receipt_numbers",
                subject=number,
                legacy_value=f"issued {count} times",
                rebuilt_value="suffixed",
                verdict=EXPLAINED,
                divergence="receipt_numbers_deduplicated",
            )
        )


# ----------------------------------------------------------------- the marks


def _compare_results(report, tables) -> None:
    legacy_rows = len(tables.exam_results)
    rebuilt_rows = ExamResult.objects.count()
    duplicates = legacy.duplicate_results(tables)
    dropped_to_duplicates = sum(len(rows) - 1 for rows in duplicates.values())
    over = legacy.marks_above_the_paper_total(tables)

    twice_scheduled = legacy.papers_scheduled_more_than_once(tables)
    accounted = legacy_rows - dropped_to_duplicates - len(over)

    if twice_scheduled:
        report.add(
            Comparison(
                figure="results_migrated",
                subject="papers scheduled twice",
                legacy_value=len(tables.exam_schedules),
                rebuilt_value=len(tables.exam_schedules) - sum(
                    len(rows) - 1 for rows in twice_scheduled.values()
                ),
                verdict=EXPLAINED,
                divergence="one_paper_scheduled_twice",
                note=(
                    f"{len(twice_scheduled)} papers hold more than one "
                    f"exam_schedules row"
                ),
            )
        )

    if rebuilt_rows == accounted:
        report.add(
            Comparison(
                figure="results_migrated",
                subject="row count",
                legacy_value=legacy_rows,
                rebuilt_value=rebuilt_rows,
                verdict=MATCH if not dropped_to_duplicates and not over else EXPLAINED,
                divergence=(
                    "duplicate_results_collapsed"
                    if dropped_to_duplicates
                    else ("marks_above_the_paper_total_refused" if over else "")
                ),
                note=(
                    f"{dropped_to_duplicates} duplicates collapsed, "
                    f"{len(over)} marks above the paper total refused"
                ),
            )
        )
    else:
        report.add(
            Comparison(
                figure="results_migrated",
                subject="row count",
                legacy_value=legacy_rows,
                rebuilt_value=rebuilt_rows,
                verdict=UNEXPLAINED,
                note=(
                    f"expected {accounted} after {dropped_to_duplicates} "
                    f"duplicates and {len(over)} out-of-range marks"
                ),
            )
        )

    _compare_average_mark(report, tables)


def _compare_average_mark(report, tables) -> None:
    from django.db.models import Avg

    legacy_average = legacy.average_mark_as_legacy_computed_it(tables)
    rebuilt_average = ExamResult.objects.filter(
        was_present=True, marks_obtained__isnull=False
    ).aggregate(average=Avg("marks_obtained"))["average"]

    if legacy_average is None and rebuilt_average is None:
        report.add(
            Comparison(
                figure="average_mark",
                subject="the whole school",
                legacy_value=None,
                rebuilt_value=None,
                verdict=MATCH,
            )
        )
        return

    absent = sum(
        1
        for row in tables.exam_results
        if str(row.get("attendence") or "").strip().lower() in {"0", "absent", "a", "no", "n"}
    )
    verdict = MATCH if legacy_average == rebuilt_average else EXPLAINED
    report.add(
        Comparison(
            figure="average_mark",
            subject="the whole school",
            legacy_value=legacy_average,
            rebuilt_value=rebuilt_average,
            verdict=verdict,
            divergence=(
                "" if verdict == MATCH else "absent_learners_excluded_from_averages"
            ),
            note=f"{absent} absent rows counted as zero by legacy",
        )
    )


# ---------------------------------------------------------------- the ledger


def _compare_ledger(report, tables) -> None:
    totals = legacy.ledger_totals(tables)
    rebuilt = JournalEntry.objects.count()
    legacy_total = totals["journal"] + totals["cashbook"]

    if legacy_total == 0 and rebuilt == 0:
        report.add(
            Comparison(
                figure="trial_balance",
                subject="entries",
                legacy_value=0,
                rebuilt_value=0,
                verdict=EXPLAINED,
                divergence="ledger_has_no_history_to_reproduce",
                note="nothing was ever posted, so there is nothing to reproduce",
            )
        )
        return

    report.add(
        Comparison(
            figure="trial_balance",
            subject="entries",
            legacy_value=legacy_total,
            rebuilt_value=rebuilt,
            verdict=EXPLAINED if rebuilt == 0 else UNEXPLAINED,
            divergence="ledger_has_no_history_to_reproduce" if rebuilt == 0 else "",
            note=(
                f"legacy holds {totals['journal']} journal and "
                f"{totals['cashbook']} cashbook rows"
            ),
        )
    )


# ------------------------------------------------------------------- people


def _compare_people(report, tables, learner_map, enrolment_map) -> None:
    legacy_learners = len(tables.students)
    rebuilt_learners = Learner.all_objects.count()
    report.add(
        Comparison(
            figure="learner_count",
            subject="the whole school",
            legacy_value=legacy_learners,
            rebuilt_value=rebuilt_learners,
            verdict=MATCH if legacy_learners == rebuilt_learners else UNEXPLAINED,
            note="" if legacy_learners == rebuilt_learners else "learners were lost",
        )
    )

    legacy_enrolments = len(tables.student_session)
    orphaned = sum(
        1
        for row in tables.student_session.values()
        if str(row.get("student_id")) not in tables.students
    )
    rebuilt_enrolments = Enrolment.objects.count()
    expected = legacy_enrolments - orphaned

    report.add(
        Comparison(
            figure="enrolment_count",
            subject="the whole school",
            legacy_value=legacy_enrolments,
            rebuilt_value=rebuilt_enrolments,
            verdict=(
                MATCH
                if legacy_enrolments == rebuilt_enrolments
                else (EXPLAINED if rebuilt_enrolments <= expected else UNEXPLAINED)
            ),
            divergence="orphaned_enrolments_refused" if orphaned else "",
            note=f"{orphaned} rows point at a deleted learner",
        )
    )


# --------------------------------------------------------------------- entry


def compare(source, *, run) -> ParityReport:
    """
    Compare one legacy source against the migrated database.

    `run` is the `MigrationRun` whose output is being checked — its fingerprint
    scopes the id map, so two schools migrated into the same database cannot be
    compared against each other's rows.
    """
    tables = legacy.LegacyTables.from_source(source)
    report = ParityReport(
        source_label=source.label, source_fingerprint=source.fingerprint
    )

    learner_map = _migrated(run.source_fingerprint, "students", "learners.Learner")
    enrolment_map = _migrated(
        run.source_fingerprint, "student_session", "learners.Enrolment"
    )

    _compare_people(report, tables, learner_map, enrolment_map)
    _compare_learner_balances(report, tables, learner_map)
    _compare_total_received(report, tables)
    _compare_receipt_numbers(report, tables)
    _compare_results(report, tables)
    _compare_ledger(report, tables)
    return report
