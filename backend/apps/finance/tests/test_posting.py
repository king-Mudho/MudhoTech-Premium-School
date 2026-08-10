"""Posting rules — one test per BR-FIN-01x."""

from datetime import date
from decimal import Decimal

import pytest

from apps.finance.models import EntryStatus, JournalEntry, JournalLine
from apps.finance.services import posting_service
from apps.finance.services.posting_service import FinanceError

pytestmark = pytest.mark.django_db


def _lines(chart, debit_code="1100", credit_code="4000", amount="1000"):
    return [
        {"account": chart[debit_code], "debit": Decimal(amount)},
        {"account": chart[credit_code], "credit": Decimal(amount)},
    ]


# ------------------------------------------------------------- the core rule


def test_a_balanced_entry_posts(chart, period):
    entry = posting_service.create_entry(
        entry_date=date(2026, 3, 1), narration="Fees banked", lines=_lines(chart)
    )
    assert entry.status == EntryStatus.POSTED
    assert entry.is_balanced
    assert entry.total_debit == Decimal("1000.0000")
    assert entry.lines.count() == 2


def test_an_unbalanced_entry_is_refused(chart, period):
    """BR-FIN-010 — the rule legacy's schema could not even express."""
    with pytest.raises(FinanceError) as exc:
        posting_service.create_entry(
            entry_date=date(2026, 3, 1),
            narration="Wrong",
            lines=[
                {"account": chart["1100"], "debit": Decimal("1000")},
                {"account": chart["4000"], "credit": Decimal("900")},
            ],
        )
    assert exc.value.code == "entry_not_balanced"
    assert "100" in exc.value.message
    assert not JournalEntry.objects.exists()


def test_a_one_line_entry_is_refused(chart, period):
    """
    BR-FIN-011. This is exactly what `Jornal::index()` wrote: a single row with
    one side filled and the other set to 0.00.
    """
    with pytest.raises(FinanceError) as exc:
        posting_service.create_entry(
            entry_date=date(2026, 3, 1),
            narration="One-sided, like legacy",
            lines=[{"account": chart["1100"], "debit": Decimal("1000")}],
        )
    assert exc.value.code == "entry_needs_two_lines"


def test_a_line_with_both_a_debit_and_a_credit_is_refused(chart, period):
    with pytest.raises(FinanceError) as exc:
        posting_service.create_entry(
            entry_date=date(2026, 3, 1),
            narration="Two-sided line",
            lines=[
                {"account": chart["1100"], "debit": Decimal("100"), "credit": Decimal("100")},
                {"account": chart["4000"], "credit": Decimal("100")},
            ],
        )
    assert exc.value.code == "line_is_two_sided"


def test_a_line_with_no_amount_is_refused(chart, period):
    with pytest.raises(FinanceError) as exc:
        posting_service.create_entry(
            entry_date=date(2026, 3, 1),
            narration="Empty line",
            lines=[
                {"account": chart["1100"], "debit": Decimal("100")},
                {"account": chart["4000"], "credit": Decimal("100")},
                {"account": chart["5300"]},
            ],
        )
    assert exc.value.code == "line_has_no_amount"


def test_an_entry_for_zero_is_refused(chart, period):
    with pytest.raises(FinanceError) as exc:
        posting_service.create_entry(
            entry_date=date(2026, 3, 1),
            narration="Nothing",
            lines=[
                {"account": chart["1100"], "debit": Decimal("0")},
                {"account": chart["4000"], "credit": Decimal("0")},
            ],
        )
    assert exc.value.code in {"line_has_no_amount", "entry_is_zero"}


def test_a_multi_line_entry_balances_across_all_lines(chart, period):
    entry = posting_service.create_entry(
        entry_date=date(2026, 3, 1),
        narration="Split receipt",
        lines=[
            {"account": chart["1000"], "debit": Decimal("300")},
            {"account": chart["1100"], "debit": Decimal("700")},
            {"account": chart["4000"], "credit": Decimal("1000")},
        ],
    )
    assert entry.is_balanced and entry.lines.count() == 3


# ------------------------------------------------------------------ accounts


def test_posting_to_a_heading_is_refused(chart, period):
    """
    BR-FIN-012. `1` is the ASSETS heading with children. Legacy joined the
    ledger to accounts on a name string and had no notion of a leaf, so a
    posting could land on a heading and be double-counted by its own children.
    """
    with pytest.raises(FinanceError) as exc:
        posting_service.create_entry(
            entry_date=date(2026, 3, 1),
            narration="To a heading",
            lines=[
                {"account": chart["1"], "debit": Decimal("100")},
                {"account": chart["4000"], "credit": Decimal("100")},
            ],
        )
    assert exc.value.code == "account_not_postable"


def test_posting_to_an_inactive_account_is_refused(chart, period):
    chart["5300"].is_active = False
    chart["5300"].save()
    with pytest.raises(FinanceError) as exc:
        posting_service.create_entry(
            entry_date=date(2026, 3, 1),
            narration="Inactive",
            lines=[
                {"account": chart["5300"], "debit": Decimal("100")},
                {"account": chart["1100"], "credit": Decimal("100")},
            ],
        )
    assert exc.value.code == "inactive_account"


def test_an_unknown_account_is_refused(chart, period):
    with pytest.raises(FinanceError) as exc:
        posting_service.create_entry(
            entry_date=date(2026, 3, 1),
            narration="Ghost",
            lines=[
                {"account": 999999, "debit": Decimal("100")},
                {"account": chart["4000"], "credit": Decimal("100")},
            ],
        )
    assert exc.value.code == "unknown_account"


# ------------------------------------------------------------------- periods


def test_a_date_outside_every_period_is_refused(chart, period):
    with pytest.raises(FinanceError) as exc:
        posting_service.create_entry(
            entry_date=date(2030, 3, 1), narration="Far future", lines=_lines(chart)
        )
    assert exc.value.code == "no_fiscal_period"


def test_nothing_posts_into_a_closed_period(chart, period):
    """
    BR-FIN-013. Legacy's `bankrec_yrperiod` was a list of year strings used to
    fill a dropdown — nothing was ever tied to it, so a signed-off year could be
    changed afterwards.
    """
    posting_service.close_period(period=period)
    with pytest.raises(FinanceError) as exc:
        posting_service.create_entry(
            entry_date=date(2026, 3, 1), narration="Backdated", lines=_lines(chart)
        )
    assert exc.value.code == "period_closed"


def test_a_period_with_drafts_cannot_be_closed(chart, period):
    posting_service.create_entry(
        entry_date=date(2026, 3, 1), narration="Draft", lines=_lines(chart), post=False
    )
    with pytest.raises(FinanceError) as exc:
        posting_service.close_period(period=period)
    assert exc.value.code == "period_has_drafts"


def test_a_reopened_period_accepts_postings_again(chart, period):
    posting_service.close_period(period=period)
    posting_service.reopen_period(period=period)
    entry = posting_service.create_entry(
        entry_date=date(2026, 3, 1), narration="After reopening", lines=_lines(chart)
    )
    assert entry.status == EntryStatus.POSTED


def test_an_entry_is_tied_to_the_period_its_date_falls_in(chart, period, prior_period):
    entry = posting_service.create_entry(
        entry_date=date(2025, 6, 1), narration="Last year", lines=_lines(chart)
    )
    assert entry.period_id == prior_period.pk


# ------------------------------------------------------------------- drafts


def test_a_draft_is_not_posted(chart, period):
    entry = posting_service.create_entry(
        entry_date=date(2026, 3, 1), narration="Draft", lines=_lines(chart), post=False
    )
    assert entry.status == EntryStatus.DRAFT
    assert entry.posted_at is None


def test_a_draft_can_be_posted_later(chart, period):
    entry = posting_service.create_entry(
        entry_date=date(2026, 3, 1), narration="Draft", lines=_lines(chart), post=False
    )
    posted = posting_service.post_entry(entry=entry)
    assert posted.status == EntryStatus.POSTED and posted.posted_at is not None


def test_a_draft_can_be_discarded(chart, period):
    entry = posting_service.create_entry(
        entry_date=date(2026, 3, 1), narration="Draft", lines=_lines(chart), post=False
    )
    posting_service.delete_draft(entry=entry)
    assert not JournalEntry.objects.filter(pk=entry.pk).exists()


def test_a_posted_entry_cannot_be_discarded(simple_entry):
    """BR-FIN-014 — posted entries are reversed, never deleted."""
    with pytest.raises(FinanceError) as exc:
        posting_service.delete_draft(entry=simple_entry)
    assert exc.value.code == "not_a_draft"


def test_posting_twice_is_refused(simple_entry):
    with pytest.raises(FinanceError) as exc:
        posting_service.post_entry(entry=simple_entry)
    assert exc.value.code == "already_posted"


# ---------------------------------------------------------------- reversals


def test_a_reversal_mirrors_the_original(simple_entry):
    reversal = posting_service.reverse_entry(entry=simple_entry)
    original = {(line.account_id, line.debit, line.credit) for line in simple_entry.lines.all()}
    mirrored = {(line.account_id, line.credit, line.debit) for line in reversal.lines.all()}
    assert original == mirrored
    assert reversal.reverses_id == simple_entry.pk

    simple_entry.refresh_from_db()
    assert simple_entry.status == EntryStatus.REVERSED


def test_a_reversal_nets_the_account_to_zero(simple_entry, chart):
    from apps.finance.services import ledger_service

    posting_service.reverse_entry(entry=simple_entry)
    assert ledger_service.account_balance(chart["1100"])["balance"] == Decimal("0.0000")


def test_an_entry_cannot_be_reversed_twice(simple_entry):
    posting_service.reverse_entry(entry=simple_entry)
    with pytest.raises(FinanceError) as exc:
        posting_service.reverse_entry(entry=simple_entry)
    assert exc.value.code == "already_reversed"


def test_a_draft_cannot_be_reversed(chart, period):
    entry = posting_service.create_entry(
        entry_date=date(2026, 3, 1), narration="Draft", lines=_lines(chart), post=False
    )
    with pytest.raises(FinanceError) as exc:
        posting_service.reverse_entry(entry=entry)
    assert exc.value.code == "not_posted"


def test_a_reversal_can_carry_a_later_date(simple_entry, period):
    reversal = posting_service.reverse_entry(
        entry=simple_entry, on_date=date(2026, 6, 1)
    )
    assert reversal.entry_date == date(2026, 6, 1)


# ------------------------------------------------------------------ numbers


def test_entry_numbers_come_from_a_sequence(chart, period):
    """
    BR-FIN-016. Legacy derived document numbers from `COUNT(*) + 1` elsewhere in
    the system, so deleting a row made the next one collide.
    """
    numbers = [
        posting_service.create_entry(
            entry_date=date(2026, 3, 1), narration=f"Entry {i}", lines=_lines(chart)
        ).number
        for i in range(3)
    ]
    assert len(set(numbers)) == 3
    assert all(n.startswith("JNL") for n in numbers)


def test_amounts_are_quantised_to_four_places(chart, period):
    entry = posting_service.create_entry(
        entry_date=date(2026, 3, 1),
        narration="Rounding",
        lines=[
            {"account": chart["1100"], "debit": Decimal("100.123456")},
            {"account": chart["4000"], "credit": Decimal("100.123456")},
        ],
    )
    assert entry.lines.first().debit == Decimal("100.1235")


def test_a_line_cannot_be_two_sided_at_the_database_level(chart, period, simple_entry):
    """The service refuses it; so does PostgreSQL, independently."""
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError), transaction.atomic():
        JournalLine.objects.create(
            entry=simple_entry,
            account=chart["1100"],
            debit=Decimal("10"),
            credit=Decimal("10"),
        )
