"""
Creating, posting and reversing journal entries.

Every rule here exists because legacy had no equivalent. `Jornal::index()` wrote
a single one-sided row straight to the `journal` table (and a duplicate to
`journaltemp`) with no balance check, no period check, no account validation and
no transaction.

BR-FIN-010  An entry's debits must equal its credits.
BR-FIN-011  An entry must have at least two lines.
BR-FIN-012  Only leaf accounts are postable.
BR-FIN-013  Nothing posts into a closed period.
BR-FIN-014  A posted entry is immutable; corrections are reversals.
BR-FIN-015  An entry and its lines are written in one transaction.
BR-FIN-016  Entry numbers come from a sequence, not a row count.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from apps.core.fields import ZERO
from apps.finance.models import (
    Account,
    EntrySource,
    EntryStatus,
    FiscalPeriod,
    JournalEntry,
    JournalLine,
)
from apps.schoolsettings.services import numbering_service

QUANTUM = Decimal("0.0001")


class FinanceError(Exception):
    """Carries a machine-readable code so the API can map it to an envelope."""

    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _quantise(value) -> Decimal:
    return Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_UP)


def period_for(entry_date, *, lock=False) -> FiscalPeriod:
    """
    The fiscal period a date falls in.

    Legacy's `bankrec_yrperiod` was a list of year strings used to populate a
    dropdown; no transaction was ever tied to one.
    """
    periods = FiscalPeriod.objects.filter(start_date__lte=entry_date, end_date__gte=entry_date)
    # Locking makes a posting and a period close take turns, so nothing can
    # post into a period in the moment it is being closed.
    period = (periods.select_for_update() if lock else periods).first()
    if period is None:
        raise FinanceError(
            "no_fiscal_period",
            f"No fiscal period covers {entry_date}. Create one before posting.",
        )
    return period


def _validate_lines(lines):
    """
    Shared validation for both drafts and direct posts.

    Returns the normalised line dicts, so callers cannot accidentally persist
    unquantised or unvalidated values.
    """
    if len(lines) < 2:
        raise FinanceError(
            "entry_needs_two_lines",
            "A journal entry needs at least two lines — one debit and one credit.",
        )

    normalised = []
    total_debit = ZERO
    total_credit = ZERO

    for index, raw in enumerate(lines):
        account = raw["account"]
        if not isinstance(account, Account):
            account = Account.objects.filter(pk=account).first()
            if account is None:
                raise FinanceError("unknown_account", f"Account {raw['account']} not found.")
        if not account.is_active:
            raise FinanceError(
                "inactive_account", f"{account.code} {account.name} is not active."
            )
        if not account.is_postable:
            # Legacy joined the ledger to accounts on a name string and had no
            # concept of a leaf, so nothing stopped a posting landing on a
            # heading and being double-counted by its own children.
            raise FinanceError(
                "account_not_postable",
                f"{account.code} {account.name} is a heading. Post to one of its "
                "sub-accounts instead.",
            )

        debit = _quantise(raw.get("debit") or ZERO)
        credit = _quantise(raw.get("credit") or ZERO)

        if debit < ZERO or credit < ZERO:
            raise FinanceError("negative_amount", "A line amount cannot be negative.")
        if debit > ZERO and credit > ZERO:
            raise FinanceError(
                "line_is_two_sided",
                f"Line {index + 1} has both a debit and a credit. Split it into two lines.",
            )
        if debit == ZERO and credit == ZERO:
            raise FinanceError(
                "line_has_no_amount", f"Line {index + 1} has neither a debit nor a credit."
            )

        total_debit += debit
        total_credit += credit
        normalised.append(
            {
                "account": account,
                "debit": debit,
                "credit": credit,
                "description": raw.get("description", ""),
                "sequence": raw.get("sequence", index),
                # Optional analysis dimension — see finance.CostCentre.
                "cost_centre": raw.get("cost_centre"),
            }
        )

    if total_debit != total_credit:
        # The rule the whole module exists for. Legacy could not express it: its
        # `journal` table has no entry to sum across.
        raise FinanceError(
            "entry_not_balanced",
            f"Debits ({total_debit}) do not equal credits ({total_credit}). "
            f"Out by {abs(total_debit - total_credit)}.",
        )
    if total_debit == ZERO:
        raise FinanceError("entry_is_zero", "An entry cannot be for nothing.")

    return normalised


@transaction.atomic
def create_entry(
    *,
    entry_date,
    narration,
    lines,
    reference="",
    source=EntrySource.MANUAL,
    post=True,
    user=None,
) -> JournalEntry:
    """
    Create an entry and its lines in one transaction, posting it by default.

    `lines` is [{account, debit, credit, description?}, ...].

    Legacy wrote each line as its own row, one HTTP request at a time, into a
    shared `journaltemp` table with no owning user — so two bookkeepers working
    at once interleaved their lines, and `delete_temp()` cleared both.
    """
    normalised = _validate_lines(lines)
    period = period_for(entry_date, lock=post)

    if post and period.is_closed:
        raise FinanceError(
            "period_closed",
            f"{period.name} is closed. Post to an open period, or reopen it.",
        )

    entry = JournalEntry.objects.create(
        number=numbering_service.allocate("journal_entry"),
        entry_date=entry_date,
        period=period,
        narration=narration,
        reference=reference,
        source=source,
        status=EntryStatus.POSTED if post else EntryStatus.DRAFT,
        posted_at=timezone.now() if post else None,
        posted_by=user if post else None,
        created_by=user,
        updated_by=user,
    )
    JournalLine.objects.bulk_create(
        [JournalLine(entry=entry, **line) for line in normalised]
    )
    return entry


@transaction.atomic
def post_entry(*, entry: JournalEntry, user=None) -> JournalEntry:
    """Post a draft. Re-validates, because the chart may have moved underneath it."""
    if entry.status == EntryStatus.POSTED:
        raise FinanceError("already_posted", f"{entry.number} is already posted.")
    if entry.status == EntryStatus.REVERSED:
        raise FinanceError("entry_reversed", f"{entry.number} has been reversed.")

    _validate_lines(
        [
            {
                "account": line.account,
                "debit": line.debit,
                "credit": line.credit,
                "description": line.description,
                "sequence": line.sequence,
                "cost_centre": line.cost_centre,
            }
            for line in entry.lines.select_related("account")
        ]
    )
    period = FiscalPeriod.objects.select_for_update().get(pk=entry.period_id)
    if period.is_closed:
        raise FinanceError("period_closed", f"{period.name} is closed.")

    entry.status = EntryStatus.POSTED
    entry.posted_at = timezone.now()
    entry.posted_by = user
    entry.updated_by = user
    entry.save(update_fields=["status", "posted_at", "posted_by", "updated_by", "updated_at"])
    return entry


@transaction.atomic
def reverse_entry(*, entry: JournalEntry, on_date=None, user=None) -> JournalEntry:
    """
    Reverse a posted entry with a mirror-image entry.

    BR-FIN-014. Legacy let any row be edited or deleted outright, so a trial
    balance signed off on Monday could differ on Tuesday with nothing recording
    that it had changed.
    """
    # Check "already reversed" first: a reversed entry is also not POSTED, and
    # "nothing to reverse" would be a confusing way to say "already done".
    if hasattr(entry, "reversed_by"):
        raise FinanceError(
            "already_reversed",
            f"{entry.number} was already reversed by {entry.reversed_by.number}.",
        )
    if entry.status != EntryStatus.POSTED:
        raise FinanceError(
            "not_posted", f"{entry.number} is not posted, so there is nothing to reverse."
        )

    on_date = on_date or entry.entry_date
    period = period_for(on_date, lock=True)
    if period.is_closed:
        raise FinanceError("period_closed", f"{period.name} is closed.")

    reversal = JournalEntry.objects.create(
        number=numbering_service.allocate("journal_entry"),
        entry_date=on_date,
        period=period,
        narration=f"Reversal of {entry.number} — {entry.narration}"[:400],
        reference=entry.reference,
        source=EntrySource.REVERSAL,
        status=EntryStatus.POSTED,
        reverses=entry,
        posted_at=timezone.now(),
        posted_by=user,
        created_by=user,
        updated_by=user,
    )
    # Debits become credits and vice versa.
    JournalLine.objects.bulk_create(
        [
            JournalLine(
                entry=reversal,
                account=line.account,
                debit=line.credit,
                credit=line.debit,
                description=line.description,
                sequence=line.sequence,
                # Carry the dimension, or reversing would leave the cost centre
                # showing a charge that the ledger no longer holds.
                cost_centre=line.cost_centre,
            )
            for line in entry.lines.select_related("account")
        ]
    )

    entry.status = EntryStatus.REVERSED
    entry.updated_by = user
    entry.save(update_fields=["status", "updated_by", "updated_at"])
    return reversal


@transaction.atomic
def close_period(*, period: FiscalPeriod, user=None) -> FiscalPeriod:
    """
    Close a period so nothing further can be posted into it.

    Refused while any draft entry sits inside it — closing the books over an
    unposted entry loses it silently.
    """
    period = FiscalPeriod.objects.select_for_update().get(pk=period.pk)
    if period.is_closed:
        return period

    drafts = JournalEntry.objects.filter(
        period=period, status=EntryStatus.DRAFT
    ).count()
    if drafts:
        raise FinanceError(
            "period_has_drafts",
            f"{period.name} still has {drafts} unposted "
            f"{'entry' if drafts == 1 else 'entries'}. Post or delete them first.",
        )

    period.is_closed = True
    period.closed_at = timezone.now()
    period.closed_by = user
    period.updated_by = user
    period.save(
        update_fields=["is_closed", "closed_at", "closed_by", "updated_by", "updated_at"]
    )
    return period


@transaction.atomic
def reopen_period(*, period: FiscalPeriod, user=None) -> FiscalPeriod:
    """Reopen a closed period. Deliberately a separate, permissioned action."""
    period.is_closed = False
    period.closed_at = None
    period.closed_by = None
    period.updated_by = user
    period.save(
        update_fields=["is_closed", "closed_at", "closed_by", "updated_by", "updated_at"]
    )
    return period


@transaction.atomic
def delete_draft(*, entry: JournalEntry) -> None:
    """
    Discard a draft. Posted entries are never deleted — they are reversed.

    This is the replacement for `delete_temp()`, which ran
    `empty_table('journaltemp')` and wiped every user's work in progress.
    """
    if entry.status != EntryStatus.DRAFT:
        raise FinanceError(
            "not_a_draft",
            f"{entry.number} is {entry.get_status_display().lower()}. "
            "Posted entries are reversed, never deleted.",
        )
    entry.delete()
