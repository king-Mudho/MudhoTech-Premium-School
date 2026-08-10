"""Reading the ledger — balances, trial balance, statements, cash book."""

from datetime import date
from decimal import Decimal

import pytest

from apps.finance.services import ledger_service, posting_service

pytestmark = pytest.mark.django_db


def _post(chart, debit_code, credit_code, amount, on=date(2026, 3, 1), narration="Test"):
    return posting_service.create_entry(
        entry_date=on,
        narration=narration,
        lines=[
            {"account": chart[debit_code], "debit": Decimal(amount)},
            {"account": chart[credit_code], "credit": Decimal(amount)},
        ],
    )


# ------------------------------------------------------------------ balances


def test_an_asset_balance_is_debits_less_credits(chart, period, bank):
    _post(chart, "1100", "4000", "1000")
    _post(chart, "5300", "1100", "300")
    assert ledger_service.account_balance(bank)["balance"] == Decimal("700.0000")


def test_a_credit_account_balance_is_signed_the_other_way(chart, period, fee_income):
    """
    BR-FIN-023. Income has a credit normal balance, so 1000 credited is a
    balance of +1000, not −1000.
    """
    _post(chart, "1100", "4000", "1000")
    assert ledger_service.account_balance(fee_income)["balance"] == Decimal("1000.0000")


def test_a_balance_respects_the_as_of_date(chart, period, bank):
    _post(chart, "1100", "4000", "1000", on=date(2026, 1, 15))
    _post(chart, "1100", "4000", "500", on=date(2026, 6, 15))
    assert ledger_service.account_balance(bank, as_of=date(2026, 3, 1))[
        "balance"
    ] == Decimal("1000.0000")


def test_a_draft_does_not_move_any_balance(chart, period, bank):
    posting_service.create_entry(
        entry_date=date(2026, 3, 1),
        narration="Draft",
        lines=[
            {"account": chart["1100"], "debit": Decimal("999")},
            {"account": chart["4000"], "credit": Decimal("999")},
        ],
        post=False,
    )
    assert ledger_service.account_balance(bank)["balance"] == Decimal("0.0000")


def test_a_reversed_entry_stays_in_the_ledger_and_is_offset(chart, period, bank):
    """
    Reversing does not un-happen a transaction. If the original were dropped from
    the ledger *and* a reversal added, the amount would come off twice.
    """
    entry = _post(chart, "1100", "4000", "1000")
    posting_service.reverse_entry(entry=entry)
    assert ledger_service.account_balance(bank)["balance"] == Decimal("0.0000")
    ledger = ledger_service.general_ledger(bank)
    assert len(ledger["rows"]) == 2, "both the original and its reversal are visible"


# ------------------------------------------------------------- trial balance


def test_a_trial_balance_balances(chart, period):
    _post(chart, "1100", "4000", "1000")
    _post(chart, "5300", "1000", "250")
    _post(chart, "1200", "4000", "700")

    result = ledger_service.trial_balance()
    assert result["balanced"]
    assert result["total_debit"] == result["total_credit"]


def test_a_trial_balance_omits_untouched_accounts(chart, period):
    _post(chart, "1100", "4000", "1000")
    codes = {row["code"] for row in ledger_service.trial_balance()["rows"]}
    assert codes == {"1100", "4000"}


def test_a_trial_balance_nets_each_account_onto_one_side(chart, period):
    """Gross columns would let contra movements inflate both sides and hide errors."""
    _post(chart, "1100", "4000", "1000")
    _post(chart, "5300", "1100", "400")

    rows = {row["code"]: row for row in ledger_service.trial_balance()["rows"]}
    assert rows["1100"]["debit"] == Decimal("600.0000")
    assert rows["1100"]["credit"] == Decimal("0.0000")


def test_a_trial_balance_respects_its_date_window(chart, period):
    _post(chart, "1100", "4000", "1000", on=date(2026, 1, 15))
    _post(chart, "1100", "4000", "500", on=date(2026, 6, 15))
    result = ledger_service.trial_balance(
        date_from=date(2026, 1, 1), date_to=date(2026, 3, 31)
    )
    rows = {row["code"]: row for row in result["rows"]}
    assert rows["1100"]["debit"] == Decimal("1000.0000")


# ------------------------------------------------------------ general ledger


def test_the_running_balance_is_computed_not_stored(chart, period, bank):
    """
    Legacy kept `balance varchar(100)` on every row, so an edit or deletion left
    every later row wrong and nothing recomputed them.
    """
    _post(chart, "1100", "4000", "1000", on=date(2026, 1, 10))
    _post(chart, "5300", "1100", "300", on=date(2026, 2, 10))
    _post(chart, "1100", "4000", "500", on=date(2026, 3, 10))

    rows = ledger_service.general_ledger(bank)["rows"]
    assert [r["balance"] for r in rows] == [
        Decimal("1000.0000"),
        Decimal("700.0000"),
        Decimal("1200.0000"),
    ]


def test_deleting_an_earlier_entry_does_not_leave_stale_balances(chart, period, bank):
    first = posting_service.create_entry(
        entry_date=date(2026, 1, 10),
        narration="Draft first",
        lines=[
            {"account": chart["1100"], "debit": Decimal("1000")},
            {"account": chart["4000"], "credit": Decimal("1000")},
        ],
        post=False,
    )
    _post(chart, "1100", "4000", "500", on=date(2026, 3, 10))
    posting_service.delete_draft(entry=first)

    rows = ledger_service.general_ledger(bank)["rows"]
    assert [r["balance"] for r in rows] == [Decimal("500.0000")]


def test_the_ledger_carries_an_opening_balance_into_a_window(chart, period, bank):
    _post(chart, "1100", "4000", "1000", on=date(2026, 1, 10))
    _post(chart, "1100", "4000", "500", on=date(2026, 6, 10))

    result = ledger_service.general_ledger(bank, date_from=date(2026, 4, 1))
    assert result["opening_balance"] == Decimal("1000.0000")
    assert result["closing_balance"] == Decimal("1500.0000")
    assert len(result["rows"]) == 1


# ---------------------------------------------------------------- statements


def test_an_income_statement_is_income_less_expenses(chart, period):
    _post(chart, "1100", "4000", "5000")
    _post(chart, "5300", "1100", "1200")
    _post(chart, "5200", "1100", "2000")

    result = ledger_service.income_statement(
        date_from=date(2026, 1, 1), date_to=date(2026, 12, 31)
    )
    assert result["total_income"] == Decimal("5000.0000")
    assert result["total_expenses"] == Decimal("3200.0000")
    assert result["surplus"] == Decimal("1800.0000")


def test_a_balance_sheet_balances(chart, period):
    _post(chart, "1100", "4000", "5000")
    _post(chart, "5300", "1100", "1200")
    _post(chart, "1200", "4000", "800")

    result = ledger_service.balance_sheet(as_of=date(2026, 12, 31))
    assert result["balanced"], (
        f"assets {result['total_assets']} vs liabilities+equity "
        f"{result['total_liabilities_and_equity']}"
    )


def test_the_retained_surplus_carries_into_the_balance_sheet(chart, period):
    _post(chart, "1100", "4000", "5000")
    _post(chart, "5300", "1100", "1200")
    result = ledger_service.balance_sheet(as_of=date(2026, 12, 31))
    assert result["retained_surplus"] == Decimal("3800.0000")
    assert result["total_assets"] == Decimal("3800.0000")


# ----------------------------------------------------------------- cash book


def test_the_cash_book_is_the_ledger_filtered_to_a_cash_account(chart, period, bank):
    _post(chart, "1100", "4000", "1000")
    result = ledger_service.cash_book(bank)
    assert result["closing_balance"] == Decimal("1000.0000")


def test_a_non_cash_account_has_no_cash_book(chart, period, receivable):
    from apps.finance.services.posting_service import FinanceError

    with pytest.raises(FinanceError) as exc:
        ledger_service.cash_book(receivable)
    assert exc.value.code == "not_a_cash_account"


def test_the_cash_position_totals_every_cash_account(chart, period):
    _post(chart, "1100", "4000", "1000")
    _post(chart, "1000", "4000", "250")

    result = ledger_service.cash_position()
    assert result["total"] == Decimal("1250.0000")
    codes = {row["code"] for row in result["rows"]}
    assert {"1000", "1100"} <= codes
