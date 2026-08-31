"""
The cash flow statement.

Legacy had `admin/Cashflowstatement.php` and a 539-line view, and like the other
three statements it never read the ledger — it re-derived movements from fee
invoices, customer invoices and uniform sales. `searchcashflows()` carries **no
permission check**; the only two `hasPrivilege` calls in that controller sit on
`studentacademicreport()` and `printBalanceFeesByGroup()`, which are copy-pasted
from the balance-fees report and gated by `balance_fees_report`.

Here the statement is derived from posted journal lines, by the **indirect
method**: start from the surplus, add back non-cash charges, adjust for the
movement in working capital, and prove the result against the actual movement on
the cash and bank accounts.

That last step is the point. A cash flow statement that cannot be tied back to
the cash accounts is a narrative, not a statement — and legacy's could not be,
because nothing it summed came from the ledger the cash sat in.

BR-RPT-001  Every figure comes from posted journal lines.
BR-RPT-002  The statement reconciles: the movement it explains equals the
            movement the cash accounts actually made, or it says so.
"""

from __future__ import annotations

from django.db.models import DecimalField, Sum, Value
from django.db.models.functions import Coalesce

from apps.core.fields import ZERO
from apps.finance.models import (
    IN_LEDGER_STATUSES,
    Account,
    AccountClass,
    JournalLine,
)
from apps.finance.services import ledger_service

MONEY = DecimalField(max_digits=18, decimal_places=4)


#: Accounts whose movement is a financing or investing flow rather than an
#: operating one. Held as account *flags*, not as a substring of a description —
#: legacy decided this kind of question with `stripos($description, 'labor')`
#: and `strtolower(trim($journal['cashbook'])) === 'sales returns journal'`.
class FlowSection:
    OPERATING = "operating"
    INVESTING = "investing"
    FINANCING = "financing"
    #: The contra of a non-cash charge. Excluded from working capital, or the
    #: charge is counted twice — once as the add-back, again as an asset move.
    NON_CASH = "non_cash"


#: Sections whose accounts are handled outside working capital.
CLASSIFIED = (FlowSection.INVESTING, FlowSection.FINANCING, FlowSection.NON_CASH)


def _cash_accounts():
    return Account.objects.filter(is_cash_account=True, is_active=True)


def cash_movement(*, date_from, date_to):
    """
    What the cash and bank accounts actually did over the window.

    This is the figure the rest of the statement has to explain.
    """
    accounts = list(_cash_accounts())
    opening = ZERO
    closing = ZERO
    for account in accounts:
        opening += ledger_service.account_balance(account, as_of=_day_before(date_from))[
            "balance"
        ]
        closing += ledger_service.account_balance(account, as_of=date_to)["balance"]
    return {
        "opening": opening,
        "closing": closing,
        "movement": closing - opening,
        "accounts": len(accounts),
    }


def _day_before(day):
    from datetime import timedelta

    return day - timedelta(days=1)


def _non_cash_charges(*, date_from, date_to):
    """
    Charges that reduced the surplus without moving cash.

    Depreciation is the one this system raises: module 10 posts
    `Dr depreciation expense / Cr accumulated depreciation`, neither of which is
    a cash account. Impairment does the same.

    Found by asking the accounts, not by matching text.
    """
    rows = []
    total = ZERO
    accounts = (
        Account.objects.select_related("type")
        .filter(is_active=True, is_non_cash_charge=True)
        .order_by("code")
    )
    for account in accounts:
        debit, credit = ledger_service.account_movement(
            account, date_from=date_from, date_to=date_to
        )
        amount = debit - credit
        if amount == ZERO:
            continue
        rows.append({"code": account.code, "name": account.name, "amount": amount})
        total += amount
    return rows, total


def _working_capital(account_class, *, date_from, date_to, exclude_ids=()):
    """
    The net movement on one statement class, ignoring cash accounts and anything
    already counted as investing or financing.

    Receivables rising is cash not yet collected, so it reduces operating cash;
    payables rising is cash not yet paid, so it increases it. The sign
    convention is applied by the caller, which knows which side it is on.
    """
    rows = []
    total = ZERO
    accounts = (
        Account.objects.select_related("type")
        .filter(
            is_active=True,
            type__account_class=account_class,
            is_cash_account=False,
        )
        .exclude(id__in=exclude_ids)
        .order_by("code")
    )
    for account in accounts:
        debit, credit = ledger_service.account_movement(
            account, date_from=date_from, date_to=date_to
        )
        net = debit - credit
        if net == ZERO:
            continue
        rows.append({"code": account.code, "name": account.name, "amount": net})
        total += net
    return rows, total


def _section_movement(section, *, date_from, date_to):
    """Cash movement attributable to one flow section, from the account flag."""
    account_ids = list(
        Account.objects.filter(is_active=True, cash_flow_section=section).values_list(
            "id", flat=True
        )
    )
    if not account_ids:
        return [], ZERO

    rows = []
    total = ZERO
    for account in (
        Account.objects.select_related("type").filter(id__in=account_ids).order_by("code")
    ):
        debit, credit = ledger_service.account_movement(
            account, date_from=date_from, date_to=date_to
        )
        # A financing inflow credits a loan account; an investing outflow debits
        # an asset. Cash effect is the opposite of the account's own movement.
        amount = credit - debit
        if amount == ZERO:
            continue
        rows.append({"code": account.code, "name": account.name, "amount": amount})
        total += amount
    return rows, total


def cash_flow_statement(*, date_from, date_to):
    """
    ★ The statement legacy could not produce, by the indirect method.

    Operating = surplus + non-cash charges − increase in operating assets
                + increase in operating liabilities
    Investing and financing come from accounts flagged as such.

    `reconciles` is the whole point: the explained movement is compared with what
    the cash accounts actually did. Legacy printed totals and never compared
    anything — its trial balance printed a debit total and a credit total side by
    side and never asked whether they were equal.
    """
    surplus = ledger_service._class_total(
        AccountClass.INCOME, date_from=date_from, date_to=date_to
    ) - ledger_service._class_total(
        AccountClass.EXPENSE, date_from=date_from, date_to=date_to
    )

    non_cash_rows, non_cash_total = _non_cash_charges(
        date_from=date_from, date_to=date_to
    )

    investing_rows, investing_total = _section_movement(
        FlowSection.INVESTING, date_from=date_from, date_to=date_to
    )
    financing_rows, financing_total = _section_movement(
        FlowSection.FINANCING, date_from=date_from, date_to=date_to
    )

    # Working capital: every non-cash asset and liability that is not already
    # counted as investing, financing, or the contra of a non-cash charge.
    classified = set(
        Account.objects.filter(cash_flow_section__in=CLASSIFIED).values_list(
            "id", flat=True
        )
    )

    asset_rows, asset_total = _working_capital(
        AccountClass.ASSET, date_from=date_from, date_to=date_to,
        exclude_ids=classified,
    )
    liability_rows, liability_total = _working_capital(
        AccountClass.LIABILITY, date_from=date_from, date_to=date_to,
        exclude_ids=classified,
    )

    # An asset rising (net debit) consumes cash; a liability rising (net credit,
    # so a negative net) releases it.
    working_capital = -asset_total - liability_total

    operating_total = surplus + non_cash_total + working_capital

    actual = cash_movement(date_from=date_from, date_to=date_to)
    explained = operating_total + investing_total + financing_total
    difference = actual["movement"] - explained
    unclassified = (
        _unclassified(date_from=date_from, date_to=date_to)
        if difference != ZERO
        else []
    )

    return {
        "date_from": date_from,
        "date_to": date_to,
        "operating": {
            "surplus": surplus,
            "non_cash_charges": non_cash_rows,
            "non_cash_total": non_cash_total,
            "working_capital_assets": asset_rows,
            "working_capital_liabilities": liability_rows,
            "working_capital_total": working_capital,
            "total": operating_total,
        },
        "investing": {"rows": investing_rows, "total": investing_total},
        "financing": {"rows": financing_rows, "total": financing_total},
        "opening_cash": actual["opening"],
        "closing_cash": actual["closing"],
        "movement": actual["movement"],
        "explained": explained,
        "difference": difference,
        #: ★ BR-RPT-002. The statement says whether it ties back.
        "reconciles": difference == ZERO,
        #: When it does not, this names the accounts that moved and have no
        #: cash-flow classification — which is almost always the reason. An
        #: operator gets a list to act on rather than a wrong number.
        "unclassified": unclassified,
        "cash_accounts": actual["accounts"],
    }


def _unclassified(*, date_from, date_to):
    """
    Accounts that moved in the period but sit in no cash-flow section and are
    not working capital — equity movements, typically.
    """
    rows = []
    accounts = (
        Account.objects.select_related("type")
        .filter(
            is_active=True,
            cash_flow_section="",
            is_cash_account=False,
            is_non_cash_charge=False,
            type__account_class=AccountClass.EQUITY,
        )
        .order_by("code")
    )
    for account in accounts:
        debit, credit = ledger_service.account_movement(
            account, date_from=date_from, date_to=date_to
        )
        if debit - credit == ZERO:
            continue
        rows.append(
            {
                "code": account.code,
                "name": account.name,
                "amount": credit - debit,
                "hint": "Set a cash-flow section on this account.",
            }
        )
    return rows
