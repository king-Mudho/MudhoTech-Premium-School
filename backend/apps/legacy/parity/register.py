"""
The register of differences the school has agreed to.

A parity run classifies every difference against this list. A difference that
matches an entry is **explained** — somebody decided it, and here is the legacy
line that caused it and the rule that replaces it. A difference that matches
nothing is **unexplained**, and that is a migration defect.

The target is `unexplained == 0`. It is never "no differences": several entries
below exist precisely because reproducing legacy's answer would mean reproducing
a bug that was costing the school money.

Adding an entry here is a decision, not a convenience. Each one needs the legacy
code path, the rule that supersedes it, and what the school should expect to see
change on the day.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Divergence:
    code: str
    figure: str
    #: Where in the legacy codebase the old answer comes from.
    legacy_source: str
    #: The business rule that replaces it.
    rule: str
    summary: str
    #: What a bursar will notice on cutover day.
    visible_effect: str


REGISTER: tuple[Divergence, ...] = (
    Divergence(
        code="paid_amount_read_at_the_wrong_depth",
        figure="learner_balance",
        legacy_source=(
            "Studentfeemaster_model::get_outstanding_fees(), line 80 — "
            "isset($amount_detail['amount']) is never true because payments are "
            "nested under \"1\", \"2\", ..."
        ),
        rule="BR-BIL-004",
        summary=(
            "Legacy's outstanding report showed every learner owing the full "
            "fee regardless of what they had paid. The rebuilt balance is a SUM "
            "over real allocation rows."
        ),
        visible_effect=(
            "Debtor balances fall. A learner who has paid in full moves from "
            "'owes the whole term' to zero."
        ),
    ),
    Divergence(
        code="two_outstanding_reports_disagree",
        figure="learner_balance",
        legacy_source=(
            "Studentfeemaster_model::get_outstanding_fees() vs "
            "::outstandingFees() — the same figure, twice, in one model file"
        ),
        rule="BR-BIL-004",
        summary=(
            "★ Legacy holds two implementations of the debtor list. One reads "
            "payments at the wrong depth and reports nothing paid; the other "
            "walks the numbered keys correctly. Which number a bursar saw "
            "depended on which menu item they clicked."
        ),
        visible_effect=(
            "Whichever of the two a school trusted, one of them was wrong. The "
            "rebuilt system has one."
        ),
    ),
    Divergence(
        code="payment_keys_above_nine_truncated",
        figure="total_received",
        legacy_source=(
            "Studentfeemaster_model::outstandingFees(), line 558 — the numbers "
            "derived table is SELECT '0' UNION ... UNION SELECT '9'"
        ),
        rule="BR-BIL-004",
        summary=(
            "Even legacy's correct reader stops at the tenth payment on a "
            "deposit row. An eleventh is silently dropped."
        ),
        visible_effect=(
            "Total takings rise slightly where any deposit row holds more than "
            "ten payments."
        ),
    ),
    Divergence(
        code="charge_derived_from_the_price_list",
        figure="learner_balance",
        legacy_source=(
            "student_fees_master.amount is 0.00 on all 95 live rows — the "
            "column was never written, and every screen re-derived the charge "
            "from fee_groups_feetype"
        ),
        rule="BR-BIL-015",
        summary=(
            "The rebuilt invoice stores what was charged, with a line per fee "
            "type. Legacy recomputed it from the current price list every time, "
            "so a price change retrospectively altered last term's invoices."
        ),
        visible_effect=(
            "Historic invoices stop moving when the fee schedule is edited."
        ),
    ),
    Divergence(
        code="unattributable_receipts_refused",
        figure="total_received",
        legacy_source=(
            "student_fees_deposite rows whose student_fees_master_id no longer "
            "exists — legacy deletes an invoice and leaves its receipts behind"
        ),
        rule="migration blocker",
        summary=(
            "★ $3,735 across 21 live rows cannot be attributed to a learner. "
            "The migration refuses it rather than attaching it to a plausible "
            "guess. Legacy's own reports also omit it — its joins are INNER — "
            "so the money is in the till and on nobody's report."
        ),
        visible_effect=(
            "Total takings in the new system are lower than the bank by this "
            "amount until somebody resolves the 21 receipts by hand."
        ),
    ),
    Divergence(
        code="receipt_numbers_deduplicated",
        figure="receipt_numbers",
        legacy_source=(
            'Studentfee::add() — "REC" . sprintf(\'%04s\', COUNT(*) + 1), a '
            "COUNT rather than a MAX"
        ),
        rule="BR-BIL-002",
        summary=(
            "Deleting any deposit made the next receipt reuse a number already "
            "printed for a parent. Migrated duplicates are suffixed and listed."
        ),
        visible_effect=(
            "A handful of receipts carry a suffix. Both parents' copies still "
            "resolve, to different receipts."
        ),
    ),
    Divergence(
        code="absent_learners_excluded_from_averages",
        figure="average_mark",
        legacy_source=(
            "exam_results.get_marks = 0 for an absent learner, counted in every "
            "average"
        ),
        rule="BR-EXM-006",
        summary=(
            "Absence and scoring nothing were indistinguishable, and absence "
            "pulled the class average down."
        ),
        visible_effect="Class and subject averages rise.",
    ),
    Divergence(
        code="duplicate_results_collapsed",
        figure="average_mark",
        legacy_source=(
            "no unique constraint on (student_id, exam_schedule_id) — a "
            "re-entered mark became a second row and both counted"
        ),
        rule="BR-EXM-002",
        summary=(
            "39 of the 1,085 live results are second rows for a learner and "
            "paper already marked. Collapsed to one; the 5 where the two marks "
            "disagree are listed individually."
        ),
        visible_effect=(
            "Result counts fall by the number of duplicates. Averages move "
            "where the duplicate carried a different mark."
        ),
    ),
    Divergence(
        code="one_paper_scheduled_twice",
        figure="results_migrated",
        legacy_source=(
            "two exam_schedules rows naming the same (exam, class, subject) — "
            "teacher_subjects allows two allocations for one class and subject, "
            "and the exam timetable follows the allocation rather than the paper"
        ),
        rule="BR-EXM-002",
        summary=(
            "★ In the live data two papers are each scheduled twice, and 39 of "
            "the 1,085 results are a learner's second mark for a subject they "
            "sat once. Legacy counted both in every average."
        ),
        visible_effect=(
            "Result counts fall from 1,085 to 1,046. Subject and class averages "
            "move for the two affected papers."
        ),
    ),
    Divergence(
        code="marks_above_the_paper_total_refused",
        figure="results_migrated",
        legacy_source="no upper bound on mark entry anywhere in the module",
        rule="BR-EXM-003",
        summary=(
            "A mark greater than the paper's full mark makes every percentage "
            "derived from it wrong. Refused and listed rather than carried "
            "across silently."
        ),
        visible_effect=(
            "Any such result is missing until the school supplies the real "
            "mark."
        ),
    ),
    Divergence(
        code="ledger_has_no_history_to_reproduce",
        figure="trial_balance",
        legacy_source="journal = 0 and cashbook = 0 against 50 accounts and 127 deposits",
        rule="BR-FIN-041",
        summary=(
            "★ Legacy never posted anything, so there is no accounting history "
            "to migrate and nothing for a trial balance to tie to. The "
            "migration invents none."
        ),
        visible_effect=(
            "The new ledger starts empty. The opening position is one dated "
            "journal agreed with the accountant against bank statements."
        ),
    ),
    Divergence(
        code="orphaned_enrolments_refused",
        figure="enrolment_count",
        legacy_source=(
            "student_session rows whose student_id points at a deleted learner"
        ),
        rule="migration blocker",
        summary=(
            "268 of 274 rows in one dump. Refused, because an enrolment for "
            "nobody carries fees and marks for nobody."
        ),
        visible_effect="Enrolment counts fall to the number of real learners.",
    ),
)

BY_CODE = {entry.code: entry for entry in REGISTER}
BY_FIGURE: dict[str, list[Divergence]] = {}
for _entry in REGISTER:
    BY_FIGURE.setdefault(_entry.figure, []).append(_entry)
