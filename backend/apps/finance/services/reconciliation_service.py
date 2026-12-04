"""
Bank reconciliation.

Legacy stored the *answer* — eight `varchar(10)` columns on `bankrec` holding
pre-computed debit and credit totals for the cash book, the transactions
outstanding and the resulting bank balance. Storing a computed result means it
can never be re-derived, and `varchar(10)` cannot hold an eight-figure balance
with decimals.

Here only the inputs are stored: the account, the statement date and the
statement balance, plus one row per ledger line the bookkeeper has ticked off.
Everything else is arithmetic performed on read.

BR-FIN-030  A reconciliation stores inputs; the difference is derived.
BR-FIN-031  Only posted lines on that bank account can be cleared.
BR-FIN-032  A line clears against at most one reconciliation.
BR-FIN-033  A reconciliation completes only when the difference is zero.
BR-FIN-034  Lines cleared on an earlier statement of the account count as cleared.
"""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.core.fields import ZERO
from apps.finance.models import (
    IN_LEDGER_STATUSES,
    BankReconciliation,
    JournalLine,
    NormalBalance,
    ReconciliationLine,
    ReconciliationStatus,
)
from apps.finance.services.ledger_service import account_balance
from apps.finance.services.posting_service import FinanceError


@transaction.atomic
def open_reconciliation(
    *, account, statement_date, statement_balance, note="", user=None
) -> BankReconciliation:
    if not account.is_bank_account:
        raise FinanceError(
            "not_a_bank_account",
            f"{account.code} {account.name} cannot be reconciled — it is not a bank account.",
        )
    if BankReconciliation.objects.filter(
        account=account, statement_date=statement_date
    ).exists():
        raise FinanceError(
            "reconciliation_exists",
            f"A reconciliation for {account.code} at {statement_date} already exists.",
        )
    return BankReconciliation.objects.create(
        account=account,
        statement_date=statement_date,
        statement_balance=statement_balance,
        note=note,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def clear_line(*, reconciliation, line_id, cleared_on=None, user=None):
    """Tick a ledger line off against the bank statement."""
    if reconciliation.status == ReconciliationStatus.COMPLETED:
        raise FinanceError(
            "reconciliation_completed",
            "This reconciliation is completed. Reopen it to change what is cleared.",
        )

    line = (
        JournalLine.objects.filter(
            pk=line_id,
            account=reconciliation.account,
            entry__status__in=IN_LEDGER_STATUSES,
        )
        .select_related("entry")
        .first()
    )
    if line is None:
        # Deliberately one message for "not found", "wrong account" and "not
        # posted" — the caller has no business distinguishing them, and each is a
        # line that must not be reconcilable.
        raise FinanceError(
            "line_not_clearable",
            "That line is not a posted line on this bank account.",
        )
    if line.entry.entry_date > reconciliation.statement_date:
        raise FinanceError(
            "line_after_statement",
            f"{line.entry.number} is dated after the statement date and cannot "
            "appear on this statement.",
        )
    if ReconciliationLine.objects.filter(line=line).exists():
        raise FinanceError(
            "line_already_cleared", "That line is already cleared on a reconciliation."
        )

    return ReconciliationLine.objects.create(
        reconciliation=reconciliation,
        line=line,
        cleared_on=cleared_on or reconciliation.statement_date,
    )


@transaction.atomic
def unclear_line(*, reconciliation, line_id):
    if reconciliation.status == ReconciliationStatus.COMPLETED:
        raise FinanceError(
            "reconciliation_completed",
            "This reconciliation is completed. Reopen it first.",
        )
    deleted, _ = ReconciliationLine.objects.filter(
        reconciliation=reconciliation, line_id=line_id
    ).delete()
    if not deleted:
        raise FinanceError("line_not_cleared", "That line is not cleared here.")


def summary(reconciliation: BankReconciliation) -> dict:
    """
    The reconciliation itself, computed.

        cash book balance at the statement date
      − movements not yet on the statement (uncleared)
      = balance the bank should be showing

    Legacy typed those figures into `cbb_dr`, `tu_dr` and `rbb_dr` by hand.
    """
    account = reconciliation.account
    book = account_balance(account, as_of=reconciliation.statement_date)["balance"]

    # BR-FIN-034. A line the bank already showed on an earlier statement of
    # this account is not outstanding now; it cannot be cleared twice, so
    # counting it as uncleared would stop every later month from balancing. A
    # line first cleared on a later statement was still outstanding here.
    cleared_ids = set(
        ReconciliationLine.objects.filter(
            reconciliation__account=account,
            reconciliation__statement_date__lte=reconciliation.statement_date,
        ).values_list("line_id", flat=True)
    )
    cleared_here = ReconciliationLine.objects.filter(reconciliation=reconciliation).count()

    uncleared_rows = []
    uncleared_total = ZERO
    lines = (
        JournalLine.objects.filter(
            account=account,
            entry__status__in=IN_LEDGER_STATUSES,
            entry__entry_date__lte=reconciliation.statement_date,
        )
        .exclude(pk__in=cleared_ids)
        .select_related("entry")
        .order_by("entry__entry_date", "id")
    )
    for line in lines:
        movement = line.debit - line.credit
        if account.normal_balance == NormalBalance.CREDIT:
            movement = -movement
        uncleared_total += movement
        uncleared_rows.append(
            {
                "line_id": line.pk,
                "date": line.entry.entry_date,
                "entry": line.entry.number,
                "narration": line.description or line.entry.narration,
                "debit": line.debit,
                "credit": line.credit,
            }
        )

    expected_bank_balance = book - uncleared_total
    difference = reconciliation.statement_balance - expected_bank_balance

    return {
        "id": reconciliation.pk,
        "account": {"code": account.code, "name": account.name},
        "statement_date": reconciliation.statement_date,
        "statement_balance": reconciliation.statement_balance,
        "status": reconciliation.status,
        "book_balance": book,
        "cleared_count": cleared_here,
        "uncleared_total": uncleared_total,
        "uncleared": uncleared_rows,
        "expected_bank_balance": expected_bank_balance,
        "difference": difference,
        "reconciled": difference == ZERO,
    }


@transaction.atomic
def complete(*, reconciliation, user=None) -> BankReconciliation:
    """
    Sign a reconciliation off. Refused unless the difference is exactly zero.

    BR-FIN-033 — the whole point of the exercise. Legacy let `diff_dr` hold any
    string at all, including a non-zero one, and called it done.
    """
    result = summary(reconciliation)
    if not result["reconciled"]:
        raise FinanceError(
            "reconciliation_not_balanced",
            f"The statement is out by {result['difference']}. Clear or correct the "
            "outstanding items before completing.",
        )

    reconciliation.status = ReconciliationStatus.COMPLETED
    reconciliation.completed_at = timezone.now()
    reconciliation.completed_by = user
    reconciliation.updated_by = user
    reconciliation.save(
        update_fields=[
            "status",
            "completed_at",
            "completed_by",
            "updated_by",
            "updated_at",
        ]
    )
    return reconciliation


@transaction.atomic
def reopen(*, reconciliation, user=None) -> BankReconciliation:
    reconciliation.status = ReconciliationStatus.OPEN
    reconciliation.completed_at = None
    reconciliation.completed_by = None
    reconciliation.updated_by = user
    reconciliation.save(
        update_fields=[
            "status",
            "completed_at",
            "completed_by",
            "updated_by",
            "updated_at",
        ]
    )
    return reconciliation
