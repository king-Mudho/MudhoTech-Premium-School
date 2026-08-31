"""
The cash flow statement.

The property that matters is that it **reconciles**: the movement it explains
equals the movement the cash accounts actually made. Legacy's statements printed
their totals and never compared anything — `trialbal.php` printed a debit total
and a credit total side by side and never asked whether they were equal.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.core.fields import ZERO
from apps.reporting.services import cashflow_service

pytestmark = pytest.mark.django_db

FROM = date(2026, 1, 1)
TO = date(2026, 12, 31)


def _statement():
    return cashflow_service.cash_flow_statement(date_from=FROM, date_to=TO)


# ------------------------------------------------------------ ★ it reconciles


def test_an_empty_ledger_reconciles_at_zero(chart, period):
    result = _statement()

    assert result["movement"] == ZERO
    assert result["explained"] == ZERO
    assert result["reconciles"] is True


def test_cash_income_is_an_operating_inflow(chart, period, post, d, c):
    """Fees banked: the surplus is the cash."""
    post(on=date(2026, 3, 1), lines=[d("1100", 1000), c("4000", 1000)])

    result = _statement()

    assert result["operating"]["surplus"] == Decimal("1000.0000")
    assert result["operating"]["total"] == Decimal("1000.0000")
    assert result["movement"] == Decimal("1000.0000")
    assert result["reconciles"] is True


def test_an_unpaid_invoice_is_income_but_not_cash(chart, period, post, d, c):
    """
    ★ Revenue earned and not collected does not move cash.

    Legacy's balance sheet set `$accounts_receivable = $total_revenue;` — every
    invoice ever raised was shown as still outstanding, and payments reduced it
    by nothing.
    """
    post(on=date(2026, 3, 1), lines=[d("1200", 1000), c("4000", 1000)])

    result = _statement()

    assert result["operating"]["surplus"] == Decimal("1000.0000")
    # Receivable rose by 1000, so working capital consumed it.
    assert result["operating"]["working_capital_total"] == Decimal("-1000.0000")
    assert result["operating"]["total"] == ZERO
    assert result["movement"] == ZERO
    assert result["reconciles"] is True


def test_collecting_the_invoice_moves_the_cash(chart, period, post, d, c):
    post(on=date(2026, 3, 1), lines=[d("1200", 1000), c("4000", 1000)])
    post(on=date(2026, 4, 1), lines=[d("1100", 600), c("1200", 600)])

    result = _statement()

    assert result["operating"]["surplus"] == Decimal("1000.0000")
    assert result["operating"]["working_capital_total"] == Decimal("-400.0000")
    assert result["operating"]["total"] == Decimal("600.0000")
    assert result["movement"] == Decimal("600.0000")
    assert result["reconciles"] is True


def test_a_payable_releases_cash(chart, period, post, d, c):
    """An expense incurred and not paid does not reduce cash."""
    post(on=date(2026, 3, 1), lines=[d("5300", 500), c("2000", 500)])

    result = _statement()

    assert result["operating"]["surplus"] == Decimal("-500.0000")
    assert result["operating"]["working_capital_total"] == Decimal("500.0000")
    assert result["operating"]["total"] == ZERO
    assert result["reconciles"] is True


# ------------------------------------------------------ ★ the non-cash charge


def test_depreciation_is_added_back(chart, period, post, d, c):
    """
    ★ The case that makes or breaks the arithmetic.

    Depreciation reduces the surplus but moves no cash, so it is added back —
    and its contra account, accumulated depreciation, must NOT then also be
    counted as a movement in working capital, or the charge lands twice.
    """
    post(on=date(2026, 3, 1), lines=[d("1100", 1000), c("4000", 1000)])
    post(on=date(2026, 12, 1), lines=[d("5700", 200), c("1600", 200)])

    result = _statement()

    assert result["operating"]["surplus"] == Decimal("800.0000")
    assert result["operating"]["non_cash_total"] == Decimal("200.0000")
    assert result["operating"]["working_capital_total"] == ZERO, (
        "accumulated depreciation must be excluded from working capital"
    )
    assert result["operating"]["total"] == Decimal("1000.0000")
    assert result["movement"] == Decimal("1000.0000")
    assert result["reconciles"] is True


def test_the_contra_account_is_not_double_counted(chart, period, post, d, c):
    """The same case, stated as the failure it would be."""
    post(on=date(2026, 12, 1), lines=[d("5700", 200), c("1600", 200)])

    result = _statement()

    assert result["operating"]["total"] == ZERO
    assert result["movement"] == ZERO
    assert result["reconciles"] is True


# ------------------------------------------------------------- ★ investing


def test_buying_an_asset_is_an_investing_outflow(chart, period, post, d, c):
    post(on=date(2026, 2, 1), lines=[d("1500", 5000), c("1100", 5000)])

    result = _statement()

    assert result["investing"]["total"] == Decimal("-5000.0000")
    assert result["operating"]["total"] == ZERO
    assert result["movement"] == Decimal("-5000.0000")
    assert result["reconciles"] is True


def test_buying_and_depreciating_together(chart, period, post, d, c):
    """The whole shape at once: income, capex and depreciation."""
    post(on=date(2026, 1, 5), lines=[d("1100", 8000), c("4000", 8000)])
    post(on=date(2026, 2, 1), lines=[d("1500", 5000), c("1100", 5000)])
    post(on=date(2026, 12, 1), lines=[d("5700", 1000), c("1600", 1000)])

    result = _statement()

    assert result["operating"]["surplus"] == Decimal("7000.0000")
    assert result["operating"]["non_cash_total"] == Decimal("1000.0000")
    assert result["operating"]["total"] == Decimal("8000.0000")
    assert result["investing"]["total"] == Decimal("-5000.0000")
    assert result["movement"] == Decimal("3000.0000")
    assert result["explained"] == Decimal("3000.0000")
    assert result["reconciles"] is True


# ------------------------------------------------------------- ★ financing


def test_funds_put_in_are_a_financing_inflow(chart, period, post, d, c):
    post(on=date(2026, 1, 2), lines=[d("1100", 20000), c("3000", 20000)])

    result = _statement()

    assert result["financing"]["total"] == Decimal("20000.0000")
    assert result["movement"] == Decimal("20000.0000")
    assert result["reconciles"] is True


# ----------------------------------------------- ★ when it does NOT reconcile


def test_an_unclassified_equity_account_is_reported(chart, period, post, d, c):
    """
    ★ The statement says it does not tie, and names what to fix.

    Legacy would have printed a number and left the reader to discover it was
    wrong. Here an operator gets the account to classify.
    """
    from apps.finance.models import Account, AccountType

    donated = Account.objects.create(
        code="3500",
        name="Donated Capital",
        type=AccountType.objects.get(name="Equity"),
    )
    post(
        on=date(2026, 1, 2),
        lines=[
            d("1100", 4000),
            {"account": donated, "credit": Decimal("4000")},
        ],
    )

    result = _statement()

    assert result["reconciles"] is False
    assert result["difference"] == Decimal("4000.0000")
    assert [row["code"] for row in result["unclassified"]] == ["3500"]
    assert "cash-flow section" in result["unclassified"][0]["hint"]


def test_a_reconciled_statement_reports_nothing_to_fix(chart, period, post, d, c):
    post(on=date(2026, 3, 1), lines=[d("1100", 100), c("4000", 100)])

    assert _statement()["unclassified"] == []


# ------------------------------------------------------------ opening cash


def test_opening_cash_excludes_the_period(chart, period, post, d, c):
    """Cash brought forward is not movement in this period."""
    from apps.finance.models import FiscalPeriod

    FiscalPeriod.objects.create(
        name="2025", start_date=date(2025, 1, 1), end_date=date(2025, 12, 31)
    )
    post(on=date(2025, 6, 1), lines=[d("1100", 300), c("4000", 300)])
    post(on=date(2026, 6, 1), lines=[d("1100", 200), c("4000", 200)])

    result = _statement()

    assert result["opening_cash"] == Decimal("300.0000")
    assert result["closing_cash"] == Decimal("500.0000")
    assert result["movement"] == Decimal("200.0000")
    assert result["reconciles"] is True


def test_cash_and_bank_are_both_counted(chart, period, post, d, c):
    post(on=date(2026, 3, 1), lines=[d("1000", 50), c("4000", 50)])
    post(on=date(2026, 3, 2), lines=[d("1100", 150), c("4000", 150)])

    result = _statement()

    assert result["closing_cash"] == Decimal("200.0000")
    assert result["cash_accounts"] == 2
