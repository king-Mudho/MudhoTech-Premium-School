"""
The parity harness, against the small school and against its defects.

The harness has one job: classify every difference between the two systems as
match, explained, or unexplained. So these tests check the classification, not
the arithmetic — and specifically that an *unexplained* difference is actually
reported as one, because a harness that quietly explains everything is worse
than no harness.
"""

from decimal import Decimal

import pytest

from apps.legacy.parity import compare as parity
from apps.legacy.parity import legacy_figures as legacy
from apps.legacy.parity.register import BY_CODE, REGISTER
from apps.legacy.runner import migrate

from .conftest import LEGACY

pytestmark = pytest.mark.django_db


def run_and_compare(source):
    result = migrate(source, dry_run=False)
    return parity.compare(source, run=result.run)


# ------------------------------------------------------- reading legacy's own maths


def test_legacys_broken_reader_finds_nothing_paid():
    """
    ★ `get_outstanding_fees()` line 80 reads `$amount_detail['amount']`, but
    payments are nested under "1", "2" and so on — so `isset()` is never true
    and every learner appears to owe the whole fee.

    Reproduced faithfully. This is what the school's debtor list actually said.
    """
    deposit = LEGACY["student_fees_deposite"][0]
    assert legacy.paid_as_the_outstanding_report_saw_it(deposit) == Decimal("0")


def test_legacys_other_reader_finds_the_payment():
    """
    ★ `outstandingFees()`, in the *same model file*, walks the numbered keys and
    gets it right. Two implementations of one figure, disagreeing — which number
    a bursar saw depended on which menu item they clicked.
    """
    deposit = LEGACY["student_fees_deposite"][0]
    assert legacy.paid_as_the_other_outstanding_report_saw_it(deposit) == Decimal("80")


def test_the_correct_reader_still_stops_at_ten_payments():
    """
    `SELECT '0' UNION ... UNION SELECT '9'` — even legacy's good reader has a
    ceiling, and an eleventh payment on one deposit row is silently dropped.
    """
    entries = {str(n): {"amount": "10"} for n in range(12)}
    import json

    deposit = {"amount_detail": json.dumps(entries)}

    assert legacy.paid_as_the_other_outstanding_report_saw_it(deposit) == Decimal("100")
    assert len(legacy.all_payment_entries(deposit)) == 12


def test_the_charge_is_derived_from_the_price_list(legacy_factory):
    """
    `student_fees_master.amount` is 0.00 on all 95 live rows, so legacy summed
    `fee_groups_feetype` instead. The harness has to do the same or every
    balance would differ for the wrong reason.
    """
    source = legacy_factory()
    tables = legacy.LegacyTables.from_source(source)
    master = tables.student_fees_master["59"]

    assert legacy.charge_for_invoice(tables, master) == Decimal("425")


# ------------------------------------------------------------- classification


def test_a_clean_school_has_nothing_unexplained(legacy):
    report = run_and_compare(legacy)

    assert report.passed, [
        (c.figure, c.subject, c.legacy_value, c.rebuilt_value, c.note)
        for c in report.unexplained
    ]
    assert report.matched > 0


def test_the_two_legacy_readers_disagreeing_is_itself_reported(legacy):
    """The finding that matters most is about legacy, not about the migration."""
    report = run_and_compare(legacy)
    assert "two_outstanding_reports_disagree" in report.by_divergence()


def test_an_empty_ledger_is_explained_not_matched(legacy):
    """
    Both sides are zero, which is not a match — it is a decision. The rebuilt
    ledger is empty because there was no accounting history to reproduce, and
    that has to be visible on the report rather than looking like agreement.
    """
    report = run_and_compare(legacy)
    ledger = [c for c in report.comparisons if c.figure == "trial_balance"]
    assert ledger and ledger[0].verdict == parity.EXPLAINED
    assert ledger[0].divergence == "ledger_has_no_history_to_reproduce"


def test_money_that_cannot_be_attributed_is_reported_not_absorbed(legacy_factory):
    """
    ★ $3,735 across 21 live rows. The harness must not quietly net it off — a
    school reconciling to the bank needs the figure named.
    """
    source = legacy_factory(
        student_fees_deposite=[
            {**LEGACY["student_fees_deposite"][0], "student_fees_master_id": 9999}
        ]
    )
    report = run_and_compare(source)

    assert "unattributable_receipts_refused" in report.by_divergence()
    row = next(
        c for c in report.comparisons if c.subject == "unattributable receipts"
    )
    assert row.legacy_value == Decimal("80")
    assert row.rebuilt_value == Decimal("0")


def test_a_duplicate_mark_is_explained(legacy_factory):
    source = legacy_factory(
        exam_results=[
            LEGACY["exam_results"][0],
            {**LEGACY["exam_results"][0], "id": 2, "get_marks": "81.00"},
        ]
    )
    report = run_and_compare(source)

    assert report.passed, [c.note for c in report.unexplained]
    assert "duplicate_results_collapsed" in report.by_divergence()


def test_a_learner_who_owes_money_and_was_not_migrated_is_unexplained(
    legacy_factory,
):
    """
    ★ The harness has to be able to fail.

    A learner with a fee and no admission number is refused by the migration —
    correctly — but that means money owed by a real child is now owed by nobody,
    and no register entry covers it. It must show as unexplained.
    """
    source = legacy_factory(
        students=[{**LEGACY["students"][0], "admission_no": ""}]
    )
    report = run_and_compare(source)

    assert not report.passed
    missing = [c for c in report.unexplained if c.figure == "learner_count"]
    assert missing, [c.figure for c in report.unexplained]


def test_marks_that_vanish_without_a_reason_are_unexplained(legacy_factory):
    """
    The other direction: rows disappearing with nothing to account for them is
    exactly what a parity run exists to catch.
    """
    source = legacy_factory()
    result = migrate(source, dry_run=False)

    from apps.examinations.models import ExamResult

    ExamResult.objects.all().delete()

    report = parity.compare(source, run=result.run)
    assert not report.passed
    assert any(c.figure == "results_migrated" for c in report.unexplained)


# ------------------------------------------------------------------ the register


def test_every_divergence_code_the_harness_emits_is_in_the_register(legacy):
    """
    A code with no register entry is a difference nobody wrote down, which is
    the thing this whole phase exists to prevent.
    """
    report = run_and_compare(legacy)
    for comparison in report.of(parity.EXPLAINED):
        assert comparison.divergence, (
            f"{comparison.figure}/{comparison.subject} is explained by nothing"
        )
        assert comparison.divergence in BY_CODE, comparison.divergence


def test_every_register_entry_carries_what_a_school_needs_to_sign_it_off():
    """
    An entry without a legacy source or a visible effect is an assertion, not a
    decision. Somebody has to be able to read this and agree to it.
    """
    for entry in REGISTER:
        assert entry.legacy_source.strip(), entry.code
        assert entry.rule.strip(), entry.code
        assert entry.visible_effect.strip(), entry.code
        assert len(entry.summary) > 40, entry.code
