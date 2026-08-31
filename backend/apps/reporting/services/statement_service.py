"""
All four statements for one period, and the checks that tie them together.

★ Legacy computed each statement independently, from operational tables, in a
view file — and then never compared any of them to anything:

* `trialbal.php` accumulates `$total_debit` and `$total_credit` and prints them
  side by side at lines 993-994. **Nothing compares them.** A trial balance's
  entire purpose is to prove that debits equal credits; this one prints two
  numbers and never asks whether they are the same. It could not have balanced
  anyway — lines 690 and 804 push derived `$cash` and `$inventory` figures onto
  the debit total, so the two columns were never summing the same population.

* `balanceshe.php` computes `$total_assets` and `$total_liabilities_and_equity`
  independently and prints both. **Nothing compares them either.**

* The net profit shown on the balance sheet is computed by
  `Balancesheet::calculate_net_profit()` in the controller **and again** in the
  view — the controller's own comment says "aligned with the view's logic" —
  so the same figure exists twice and can drift.

Here the four statements come from one ledger and the pack states, explicitly,
whether they agree with each other.

BR-RPT-005  The pack reports every consistency check it can make, and says
            plainly when one fails.
"""

from __future__ import annotations

from apps.core.fields import ZERO
from apps.finance.services import ledger_service
from apps.reporting.services import cashflow_service


class StatementError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def statement_pack(*, date_from, date_to):
    """
    Trial balance, income statement, balance sheet and cash flow for one period.

    The `checks` list is the part legacy had no equivalent of at all.
    """
    if date_to < date_from:
        raise StatementError(
            "range_backwards", "The end of the period is before its start."
        )

    trial = ledger_service.trial_balance(date_from=date_from, date_to=date_to)
    income = ledger_service.income_statement(date_from=date_from, date_to=date_to)
    balance = ledger_service.balance_sheet(as_of=date_to)
    cash_flow = cashflow_service.cash_flow_statement(
        date_from=date_from, date_to=date_to
    )

    checks = _checks(
        trial=trial, income=income, balance=balance, cash_flow=cash_flow,
        date_from=date_from, date_to=date_to,
    )

    return {
        "date_from": date_from,
        "date_to": date_to,
        "trial_balance": trial,
        "income_statement": income,
        "balance_sheet": balance,
        "cash_flow": cash_flow,
        "checks": checks,
        "consistent": all(check["passed"] for check in checks),
    }


def _check(name, passed, *, expected=None, actual=None, note=""):
    return {
        "name": name,
        "passed": bool(passed),
        "expected": expected,
        "actual": actual,
        "note": note,
    }


def _checks(*, trial, income, balance, cash_flow, date_from, date_to):
    """
    Every tie between the statements that can be stated as an equality.

    Each one is a question legacy printed the inputs to and never asked.
    """
    checks = [
        _check(
            "The trial balance balances",
            trial["balanced"],
            expected=trial["total_debit"],
            actual=trial["total_credit"],
            note="Debits equal credits. Legacy printed both totals and never compared them.",
        ),
        _check(
            "The balance sheet balances",
            balance["balanced"],
            expected=balance["total_assets"],
            actual=balance["total_liabilities_and_equity"],
            note=(
                "Assets equal liabilities plus equity. Legacy computed both "
                "sides and never compared them either."
            ),
        ),
        _check(
            "The cash flow ties to the cash accounts",
            cash_flow["reconciles"],
            expected=cash_flow["movement"],
            actual=cash_flow["explained"],
            note=(
                "The movement the statement explains equals the movement the "
                "cash and bank accounts actually made."
            ),
        ),
    ]

    # The surplus on the income statement is the surplus the cash flow starts
    # from. Two different services computing the same figure must agree.
    checks.append(
        _check(
            "The cash flow starts from the income statement's surplus",
            income["surplus"] == cash_flow["operating"]["surplus"],
            expected=income["surplus"],
            actual=cash_flow["operating"]["surplus"],
            note=(
                "Legacy computed net profit in the balance-sheet controller and "
                "again in its view, and the two could drift."
            ),
        )
    )

    # The closing cash on the cash flow is the cash line on the balance sheet.
    # Two independent paths to the same number: the cash flow walks the cash
    # accounts, the balance sheet aggregates the asset class.
    from apps.finance.models import Account

    cash_codes = set(
        Account.objects.filter(is_cash_account=True, is_active=True).values_list(
            "code", flat=True
        )
    )
    cash_on_sheet = sum(
        (row["amount"] for row in balance["assets"] if row["code"] in cash_codes),
        ZERO,
    )
    checks.append(
        _check(
            "Closing cash agrees with the balance sheet",
            cash_flow["closing_cash"] == cash_on_sheet,
            expected=cash_on_sheet,
            actual=cash_flow["closing_cash"],
            note=(
                "The cash the statement ends with is the cash the balance sheet "
                "reports, reached by a different route."
            ),
        )
    )

    return checks
