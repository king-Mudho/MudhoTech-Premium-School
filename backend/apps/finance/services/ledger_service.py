"""
Reading the ledger — account balances, general ledger, trial balance, and the
income statement / balance sheet built on top of them.

The defining change from legacy: **every figure here is derived from posted
journal lines.** Legacy's trial balance was assembled inside a 1,400-line view
file that re-aggregated fees invoices, customer invoices, uniform sales,
discounts and fines and hand-assigned each total to a GL code — so it was not a
trial balance at all, it was a parallel calculation that could not disagree with
the ledger because it never consulted it.

BR-FIN-020  A balance is aggregated from lines, never stored.
BR-FIN-021  Drafts never appear in a statement; reversed entries do.
BR-FIN-022  A trial balance always balances, or the data is corrupt.
BR-FIN-023  Signs follow the account's normal balance.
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
    NormalBalance,
)

MONEY = DecimalField(max_digits=18, decimal_places=4)


def _posted_lines(*, date_from=None, date_to=None, account_ids=None):
    """
    The one queryset every report is built on.

    BR-FIN-021 — drafts are excluded here, once, rather than being filtered (or
    forgotten) at each call site. Reversed entries stay in: see
    `IN_LEDGER_STATUSES`.
    """
    qs = JournalLine.objects.filter(entry__status__in=IN_LEDGER_STATUSES)
    if date_from:
        qs = qs.filter(entry__entry_date__gte=date_from)
    if date_to:
        qs = qs.filter(entry__entry_date__lte=date_to)
    if account_ids is not None:
        qs = qs.filter(account_id__in=account_ids)
    return qs


def account_movement(account: Account, *, date_from=None, date_to=None):
    """Total debits and credits on one account over a window."""
    totals = _posted_lines(
        date_from=date_from, date_to=date_to, account_ids=[account.pk]
    ).aggregate(
        debit=Coalesce(Sum("debit"), Value(ZERO), output_field=MONEY),
        credit=Coalesce(Sum("credit"), Value(ZERO), output_field=MONEY),
    )
    return totals["debit"], totals["credit"]


def account_balance(account: Account, *, as_of=None) -> "dict":
    """
    An account's balance, signed the way an accountant expects.

    An asset with 500 debits and 200 credits has a balance of 300 *debit*. The
    same arithmetic on a liability is a 300 credit. Legacy stored
    `balance_totals varchar(100)` on `glledger_account` and never updated it from
    any posting, because nothing ever posted.
    """
    debit, credit = account_movement(account, date_to=as_of)
    net = debit - credit
    normal = account.normal_balance
    return {
        "account": account,
        "debit": debit,
        "credit": credit,
        # Positive means "in the direction this account normally moves".
        "balance": net if normal == NormalBalance.DEBIT else -net,
        "normal_balance": normal,
    }


def trial_balance(*, date_from=None, date_to=None, include_zero=False):
    """
    Every postable account with its debit and credit totals.

    A trial balance that does not balance means the data is corrupt, which is why
    the totals are returned alongside the rows and asserted in the parity suite.
    Legacy's version could not fail this way — and could not pass it either,
    because it never read the ledger.
    """
    rows = []
    total_debit = ZERO
    total_credit = ZERO

    accounts = (
        Account.objects.select_related("type")
        .filter(is_active=True)
        .order_by("code")
    )
    movements = {
        row["account_id"]: row
        for row in _posted_lines(date_from=date_from, date_to=date_to)
        .values("account_id")
        .annotate(
            debit=Coalesce(Sum("debit"), Value(ZERO), output_field=MONEY),
            credit=Coalesce(Sum("credit"), Value(ZERO), output_field=MONEY),
        )
    }

    for account in accounts:
        movement = movements.get(account.pk)
        debit = movement["debit"] if movement else ZERO
        credit = movement["credit"] if movement else ZERO
        if not include_zero and debit == ZERO and credit == ZERO:
            continue

        # A trial balance shows the *net* on one side, not both gross columns —
        # otherwise contra movements inflate both sides equally and hide errors.
        net = debit - credit
        rows.append(
            {
                "account_id": account.pk,
                "code": account.code,
                "name": account.name,
                "account_class": account.type.account_class,
                "type": account.type.name,
                "debit": net if net > ZERO else ZERO,
                "credit": -net if net < ZERO else ZERO,
            }
        )
        if net > ZERO:
            total_debit += net
        else:
            total_credit += -net

    return {
        "date_from": date_from,
        "date_to": date_to,
        "rows": rows,
        "total_debit": total_debit,
        "total_credit": total_credit,
        "balanced": total_debit == total_credit,
    }


def general_ledger(account: Account, *, date_from=None, date_to=None):
    """
    Every posted line on one account, with a **computed** running balance.

    Legacy stored the running balance in a `varchar` column on each row. Any
    edit, deletion or out-of-order insert left every later row wrong, and nothing
    recomputed them. Here the running balance is produced on read, so it is
    always consistent with the lines above it.
    """
    opening = ZERO
    if date_from:
        prior = _posted_lines(date_to=None, account_ids=[account.pk]).filter(
            entry__entry_date__lt=date_from
        ).aggregate(
            debit=Coalesce(Sum("debit"), Value(ZERO), output_field=MONEY),
            credit=Coalesce(Sum("credit"), Value(ZERO), output_field=MONEY),
        )
        net = prior["debit"] - prior["credit"]
        opening = net if account.normal_balance == NormalBalance.DEBIT else -net

    lines = (
        _posted_lines(date_from=date_from, date_to=date_to, account_ids=[account.pk])
        .select_related("entry")
        .order_by("entry__entry_date", "entry_id", "sequence", "id")
    )

    running = opening
    rows = []
    for line in lines:
        movement = line.debit - line.credit
        if account.normal_balance == NormalBalance.CREDIT:
            movement = -movement
        running += movement
        rows.append(
            {
                "date": line.entry.entry_date,
                "entry": line.entry.number,
                "entry_id": line.entry_id,
                "narration": line.description or line.entry.narration,
                "reference": line.entry.reference,
                "debit": line.debit,
                "credit": line.credit,
                "balance": running,
            }
        )

    return {
        "account": {"id": account.pk, "code": account.code, "name": account.name},
        "date_from": date_from,
        "date_to": date_to,
        "opening_balance": opening,
        "rows": rows,
        "closing_balance": running,
    }


def _class_total(account_class, *, date_from=None, date_to=None):
    """Net movement across a whole statement class, in its natural direction."""
    totals = _posted_lines(date_from=date_from, date_to=date_to).filter(
        account__type__account_class=account_class
    ).aggregate(
        debit=Coalesce(Sum("debit"), Value(ZERO), output_field=MONEY),
        credit=Coalesce(Sum("credit"), Value(ZERO), output_field=MONEY),
    )
    net = totals["debit"] - totals["credit"]
    normal = {
        AccountClass.ASSET: NormalBalance.DEBIT,
        AccountClass.EXPENSE: NormalBalance.DEBIT,
    }.get(account_class, NormalBalance.CREDIT)
    return net if normal == NormalBalance.DEBIT else -net


def _class_rows(account_class, *, date_from=None, date_to=None):
    rows = []
    accounts = (
        Account.objects.select_related("type")
        .filter(is_active=True, type__account_class=account_class)
        .order_by("code")
    )
    for account in accounts:
        debit, credit = account_movement(account, date_from=date_from, date_to=date_to)
        net = debit - credit
        if account_class in (AccountClass.ASSET, AccountClass.EXPENSE):
            balance = net
        else:
            balance = -net
        if balance == ZERO:
            continue
        rows.append(
            {
                "code": account.code,
                "name": account.name,
                "type": account.type.name,
                "amount": balance,
            }
        )
    return rows


def income_statement(*, date_from, date_to):
    """
    Income less expenses over a period, straight from the ledger.

    Legacy's `admin/Incomestatement.php` plus its 951-line view re-derived every
    figure from operational tables and converted currency with a rate it looked
    up at report time and never filtered by date.
    """
    income_rows = _class_rows(AccountClass.INCOME, date_from=date_from, date_to=date_to)
    expense_rows = _class_rows(
        AccountClass.EXPENSE, date_from=date_from, date_to=date_to
    )
    total_income = _class_total(AccountClass.INCOME, date_from=date_from, date_to=date_to)
    total_expense = _class_total(
        AccountClass.EXPENSE, date_from=date_from, date_to=date_to
    )
    return {
        "date_from": date_from,
        "date_to": date_to,
        "income": income_rows,
        "expenses": expense_rows,
        "total_income": total_income,
        "total_expenses": total_expense,
        "surplus": total_income - total_expense,
    }


def balance_sheet(*, as_of):
    """
    Assets, liabilities and equity as at a date.

    The retained surplus is computed from income less expenses to date rather
    than stored, so the sheet balances by construction.
    """
    assets = _class_rows(AccountClass.ASSET, date_to=as_of)
    liabilities = _class_rows(AccountClass.LIABILITY, date_to=as_of)
    equity = _class_rows(AccountClass.EQUITY, date_to=as_of)

    total_assets = _class_total(AccountClass.ASSET, date_to=as_of)
    total_liabilities = _class_total(AccountClass.LIABILITY, date_to=as_of)
    total_equity = _class_total(AccountClass.EQUITY, date_to=as_of)
    retained = _class_total(AccountClass.INCOME, date_to=as_of) - _class_total(
        AccountClass.EXPENSE, date_to=as_of
    )

    return {
        "as_of": as_of,
        "assets": assets,
        "liabilities": liabilities,
        "equity": equity,
        "total_assets": total_assets,
        "total_liabilities": total_liabilities,
        "total_equity": total_equity,
        "retained_surplus": retained,
        "total_liabilities_and_equity": total_liabilities + total_equity + retained,
        "balanced": total_assets == total_liabilities + total_equity + retained,
    }


def cash_book(account: Account, *, date_from=None, date_to=None):
    """
    The cash book: the ledger, filtered to one cash or bank account.

    Legacy kept `cashbook` as a **separate table** with the same columns as
    `journal`, so cash movements existed in one place and the rest of the ledger
    in another, with nothing keeping them consistent.
    """
    if not account.is_cash_account:
        from apps.finance.services.posting_service import FinanceError

        raise FinanceError(
            "not_a_cash_account",
            f"{account.code} {account.name} is not a cash or bank account.",
        )
    return general_ledger(account, date_from=date_from, date_to=date_to)


def cash_position(*, as_of=None):
    """Every cash and bank account with its balance — the treasury view."""
    rows = []
    total = ZERO
    accounts = (
        Account.objects.select_related("type", "currency")
        .filter(is_cash_account=True, is_active=True)
        .order_by("code")
    )
    for account in accounts:
        result = account_balance(account, as_of=as_of)
        rows.append(
            {
                "code": account.code,
                "name": account.name,
                "is_bank_account": account.is_bank_account,
                "currency": account.currency.code if account.currency_id else None,
                "balance": result["balance"],
            }
        )
        total += result["balance"]
    return {"as_of": as_of, "rows": rows, "total": total}


def cost_centre_analysis(*, cost_centre=None, kind=None, date_from=None, date_to=None):
    """
    Spend and income by cost centre, straight from the ledger.

    This is the general form of what legacy called "MV Expenses" — a report over
    a `varchar(100)` vehicle number on the cash book, which could analyse
    vehicles and nothing else. Because the dimension lives on the journal line,
    the same report serves departments, projects and locations.

    Its "All vehicles" branch also dropped the filter entirely and returned
    **every cash book row in the range**, so selecting All reported the whole
    cash book as motor-vehicle expense. Here, "all" means all *attributed*
    lines: an untagged posting is never counted against a cost centre.
    """
    from apps.finance.models import CostCentre

    lines = _posted_lines(date_from=date_from, date_to=date_to).exclude(
        cost_centre__isnull=True
    )
    if cost_centre is not None:
        lines = lines.filter(cost_centre=cost_centre)
    if kind:
        lines = lines.filter(cost_centre__kind=kind)

    rows = []
    total_debit = ZERO
    total_credit = ZERO
    grouped = (
        lines.values("cost_centre_id", "cost_centre__code", "cost_centre__name",
                     "cost_centre__kind")
        .annotate(
            debit=Coalesce(Sum("debit"), Value(ZERO), output_field=MONEY),
            credit=Coalesce(Sum("credit"), Value(ZERO), output_field=MONEY),
        )
        .order_by("cost_centre__code")
    )
    for row in grouped:
        net = row["debit"] - row["credit"]
        rows.append(
            {
                "cost_centre": row["cost_centre_id"],
                "code": row["cost_centre__code"],
                "name": row["cost_centre__name"],
                "kind": row["cost_centre__kind"],
                "debit": row["debit"],
                "credit": row["credit"],
                # Net spend: debits are costs, credits are recoveries.
                "net": net,
            }
        )
        total_debit += row["debit"]
        total_credit += row["credit"]

    return {
        "date_from": date_from,
        "date_to": date_to,
        "kind": kind,
        "rows": rows,
        "total_debit": total_debit,
        "total_credit": total_credit,
        "total_net": total_debit - total_credit,
    }


def cost_centre_detail(*, cost_centre, date_from=None, date_to=None):
    """Every attributed line for one cost centre — the drill-down."""
    lines = (
        _posted_lines(date_from=date_from, date_to=date_to)
        .filter(cost_centre=cost_centre)
        .select_related("entry", "account")
        .order_by("entry__entry_date", "entry_id", "sequence", "id")
    )
    rows = []
    total = ZERO
    for line in lines:
        net = line.debit - line.credit
        total += net
        rows.append(
            {
                "date": line.entry.entry_date,
                "entry": line.entry.number,
                "entry_id": line.entry_id,
                "account_code": line.account.code,
                "account_name": line.account.name,
                "narration": line.description or line.entry.narration,
                "reference": line.entry.reference,
                "debit": line.debit,
                "credit": line.credit,
            }
        )
    return {
        "cost_centre": {
            "id": cost_centre.pk,
            "code": cost_centre.code,
            "name": cost_centre.name,
            "kind": cost_centre.kind,
        },
        "date_from": date_from,
        "date_to": date_to,
        "rows": rows,
        "total": total,
    }
