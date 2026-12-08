"""Bank reconciliation — inputs stored, everything else derived."""

from datetime import date
from decimal import Decimal

import pytest

from apps.finance.models import ReconciliationStatus
from apps.finance.services import posting_service, reconciliation_service
from apps.finance.services.posting_service import FinanceError

pytestmark = pytest.mark.django_db


@pytest.fixture
def banked(chart, period):
    """Three deposits into the bank during March."""
    entries = []
    for day, amount in [(5, "1000"), (12, "500"), (20, "250")]:
        entries.append(
            posting_service.create_entry(
                entry_date=date(2026, 3, day),
                narration=f"Deposit {day} March",
                lines=[
                    {"account": chart["1100"], "debit": Decimal(amount)},
                    {"account": chart["4000"], "credit": Decimal(amount)},
                ],
            )
        )
    return entries


def _bank_line(entry, bank):
    return entry.lines.get(account=bank)


def test_a_reconciliation_stores_only_its_inputs(bank, period):
    rec = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("1500")
    )
    assert rec.statement_balance == Decimal("1500.0000")
    assert rec.status == ReconciliationStatus.OPEN
    # No stored difference, no stored book balance — legacy kept eight such
    # columns, every one a varchar(10).
    assert not hasattr(rec, "diff_dr")


def test_a_non_bank_account_cannot_be_reconciled(cash, period):
    with pytest.raises(FinanceError) as exc:
        reconciliation_service.open_reconciliation(
            account=cash, statement_date=date(2026, 3, 31), statement_balance=Decimal("0")
        )
    assert exc.value.code == "not_a_bank_account"


def test_everything_uncleared_means_the_difference_is_the_book_balance(
    bank, banked, period
):
    rec = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("0")
    )
    result = reconciliation_service.summary(rec)
    assert result["book_balance"] == Decimal("1750.0000")
    assert result["uncleared_total"] == Decimal("1750.0000")
    assert result["expected_bank_balance"] == Decimal("0.0000")
    assert result["reconciled"] is True


def test_clearing_lines_moves_the_expected_bank_balance(bank, banked, period):
    rec = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("1500")
    )
    reconciliation_service.clear_line(
        reconciliation=rec, line_id=_bank_line(banked[0], bank).pk
    )
    reconciliation_service.clear_line(
        reconciliation=rec, line_id=_bank_line(banked[1], bank).pk
    )

    result = reconciliation_service.summary(rec)
    assert result["cleared_count"] == 2
    assert result["expected_bank_balance"] == Decimal("1500.0000")
    assert result["difference"] == Decimal("0.0000")
    assert result["reconciled"] is True


def test_uncleared_items_are_listed_not_just_totalled(bank, banked, period):
    rec = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("1500")
    )
    reconciliation_service.clear_line(
        reconciliation=rec, line_id=_bank_line(banked[0], bank).pk
    )
    result = reconciliation_service.summary(rec)
    assert len(result["uncleared"]) == 2
    assert {row["entry"] for row in result["uncleared"]} == {
        banked[1].number,
        banked[2].number,
    }


def test_a_line_cannot_be_cleared_twice(bank, banked, period):
    rec = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("1500")
    )
    line_id = _bank_line(banked[0], bank).pk
    reconciliation_service.clear_line(reconciliation=rec, line_id=line_id)
    with pytest.raises(FinanceError) as exc:
        reconciliation_service.clear_line(reconciliation=rec, line_id=line_id)
    assert exc.value.code == "line_already_cleared"


def test_a_line_on_another_account_cannot_be_cleared(bank, banked, period, chart):
    rec = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("1500")
    )
    income_line = banked[0].lines.get(account=chart["4000"])
    with pytest.raises(FinanceError) as exc:
        reconciliation_service.clear_line(reconciliation=rec, line_id=income_line.pk)
    assert exc.value.code == "line_not_clearable"


def test_a_draft_line_cannot_be_cleared(bank, period, chart):
    draft = posting_service.create_entry(
        entry_date=date(2026, 3, 5),
        narration="Draft deposit",
        lines=[
            {"account": chart["1100"], "debit": Decimal("100")},
            {"account": chart["4000"], "credit": Decimal("100")},
        ],
        post=False,
    )
    rec = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("0")
    )
    with pytest.raises(FinanceError) as exc:
        reconciliation_service.clear_line(
            reconciliation=rec, line_id=draft.lines.get(account=bank).pk
        )
    assert exc.value.code == "line_not_clearable"


def test_a_line_dated_after_the_statement_cannot_be_cleared(bank, period, chart):
    late = posting_service.create_entry(
        entry_date=date(2026, 4, 5),
        narration="April deposit",
        lines=[
            {"account": chart["1100"], "debit": Decimal("100")},
            {"account": chart["4000"], "credit": Decimal("100")},
        ],
    )
    rec = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("0")
    )
    with pytest.raises(FinanceError) as exc:
        reconciliation_service.clear_line(
            reconciliation=rec, line_id=late.lines.get(account=bank).pk
        )
    assert exc.value.code == "line_after_statement"


def test_unclearing_puts_a_line_back(bank, banked, period):
    rec = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("1500")
    )
    line_id = _bank_line(banked[0], bank).pk
    reconciliation_service.clear_line(reconciliation=rec, line_id=line_id)
    reconciliation_service.unclear_line(reconciliation=rec, line_id=line_id)
    assert reconciliation_service.summary(rec)["cleared_count"] == 0


def test_completing_is_refused_while_the_statement_is_out(bank, banked, period):
    """
    BR-FIN-033 — the whole point. Legacy let `diff_dr` hold any string, including
    a non-zero one, and still called the reconciliation done.
    """
    rec = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("999")
    )
    with pytest.raises(FinanceError) as exc:
        reconciliation_service.complete(reconciliation=rec)
    assert exc.value.code == "reconciliation_not_balanced"
    assert "999" in exc.value.message or "-" in exc.value.message


def test_completing_succeeds_when_the_difference_is_zero(bank, banked, period):
    rec = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("1750")
    )
    for entry in banked:
        reconciliation_service.clear_line(
            reconciliation=rec, line_id=_bank_line(entry, bank).pk
        )
    completed = reconciliation_service.complete(reconciliation=rec)
    assert completed.status == ReconciliationStatus.COMPLETED
    assert completed.completed_at is not None


def test_a_completed_reconciliation_is_frozen(bank, banked, period):
    rec = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("1750")
    )
    for entry in banked:
        reconciliation_service.clear_line(
            reconciliation=rec, line_id=_bank_line(entry, bank).pk
        )
    reconciliation_service.complete(reconciliation=rec)

    with pytest.raises(FinanceError) as exc:
        reconciliation_service.unclear_line(
            reconciliation=rec, line_id=_bank_line(banked[0], bank).pk
        )
    assert exc.value.code == "reconciliation_completed"


def test_reopening_unfreezes_it(bank, banked, period):
    rec = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("1750")
    )
    for entry in banked:
        reconciliation_service.clear_line(
            reconciliation=rec, line_id=_bank_line(entry, bank).pk
        )
    reconciliation_service.complete(reconciliation=rec)
    reconciliation_service.reopen(reconciliation=rec)

    reconciliation_service.unclear_line(
        reconciliation=rec, line_id=_bank_line(banked[0], bank).pk
    )
    assert reconciliation_service.summary(rec)["cleared_count"] == 2


def test_two_reconciliations_cannot_cover_the_same_account_and_date(bank, period):
    reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("0")
    )
    with pytest.raises(FinanceError) as exc:
        reconciliation_service.open_reconciliation(
            account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("0")
        )
    assert exc.value.code == "reconciliation_exists"


def test_the_next_months_reconciliation_counts_last_months_cleared_lines_as_cleared(bank, banked, period, chart):
    """
    BR-FIN-034. March cleared all three deposits. In April the bank shows them
    plus April's own deposit; they cannot be cleared again, so April must treat
    them as already on a statement, or it can never balance.
    """
    march = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("1750")
    )
    for entry in banked:
        reconciliation_service.clear_line(reconciliation=march, line_id=_bank_line(entry, bank).pk)
    reconciliation_service.complete(reconciliation=march)

    april_deposit = posting_service.create_entry(
        entry_date=date(2026, 4, 10), narration="Deposit 10 April",
        lines=[{"account": chart["1100"], "debit": Decimal("300")},
               {"account": chart["4000"], "credit": Decimal("300")}],
    )
    april = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 4, 30), statement_balance=Decimal("2050")
    )
    reconciliation_service.clear_line(reconciliation=april, line_id=_bank_line(april_deposit, bank).pk)
    result = reconciliation_service.summary(april)
    assert result["uncleared"] == []
    assert result["reconciled"] is True
    reconciliation_service.complete(reconciliation=april)


def test_a_line_cleared_in_a_later_month_was_still_outstanding_earlier(bank, banked, period):
    """Looking back at March, a deposit the bank only showed in April was outstanding then."""
    march = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 3, 31), statement_balance=Decimal("1500")
    )
    for entry in banked[:2]:
        reconciliation_service.clear_line(reconciliation=march, line_id=_bank_line(entry, bank).pk)
    april = reconciliation_service.open_reconciliation(
        account=bank, statement_date=date(2026, 4, 30), statement_balance=Decimal("1750")
    )
    reconciliation_service.clear_line(reconciliation=april, line_id=_bank_line(banked[2], bank).pk)
    march_result = reconciliation_service.summary(march)
    assert [row["entry"] for row in march_result["uncleared"]] == [banked[2].number]
    assert march_result["reconciled"] is True
    assert reconciliation_service.summary(april)["reconciled"] is True
