"""
Functional parity — the finance cluster.

Legacy's General Ledger, Journal, Cash Book and Bank Reconciliation are four
modules built on tables that store every amount as `varchar`, have no
relationship to one another, and receive nothing from the rest of the system.
Every test here therefore asserts a **recorded departure**, and each names the
legacy artefact it departs from.
"""

from datetime import date
from decimal import Decimal

import pytest
from django.db.models import Sum

from apps.finance.models import (
    IN_LEDGER_STATUSES,
    Account,
    BankReconciliation,
    EntryStatus,
    JournalEntry,
    JournalLine,
)
from apps.finance.services import ledger_service, posting_service
from apps.finance.services.posting_service import FinanceError

pytestmark = pytest.mark.django_db


def _post(chart, debit, credit, amount, on=date(2026, 3, 1)):
    return posting_service.create_entry(
        entry_date=on,
        narration="Test",
        lines=[
            {"account": chart[debit], "debit": Decimal(amount)},
            {"account": chart[credit], "credit": Decimal(amount)},
        ],
    )


# ------------------------------------------------------------------- types


def test_parity_ledger_money_is_decimal_not_varchar():
    """
    **Deprecate** MKS. `cashbook.debit`, `.credit` and `.balance` are all
    `varchar(100)`; `journal` is the same; `glledger_account.balance_totals` is
    `varchar(100)`; and `bankrec.cbb_dr` is `varchar(10)`, which cannot hold an
    eight-figure balance with decimals at all.
    """
    for field_name in ("debit", "credit"):
        field = JournalLine._meta.get_field(field_name)
        assert field.get_internal_type() == "DecimalField"
        assert (field.max_digits, field.decimal_places) == (18, 4)

    field = BankReconciliation._meta.get_field("statement_balance")
    assert (field.max_digits, field.decimal_places) == (18, 4)


def test_parity_entry_dates_are_real_dates():
    """
    **Deprecate** MKS. `cashbook.date varchar(20)`, `date_captured varchar(100)`
    holding `date('d-m-Y h:i:sa')` — unsortable text.
    """
    assert JournalEntry._meta.get_field("entry_date").get_internal_type() == "DateField"


def test_parity_accounts_are_foreign_keys_not_name_strings(chart, period):
    """
    **Deprecate** MKS. `Studentfeemaster_model` joins with
    `'cashbook.account = glledger_account.name'` — a join on a **name**. Renaming
    an account silently detached its entire history.
    """
    assert JournalLine._meta.get_field("account").many_to_one
    assert Account._meta.get_field("type").many_to_one
    assert Account._meta.get_field("parent").many_to_one


# ------------------------------------------------------------- double entry


def test_parity_an_entry_groups_its_lines(chart, period):
    """
    ★ **Deprecate** MKS — the defect the whole module exists to fix.

    Legacy's `journal` table has one row per posting, with a single `debit`
    column, a single `credit` column and one `account varchar(200)`. There is no
    entry to group lines, so *nothing in the schema could express* the rule that
    debits equal credits — and `Jornal::index()` wrote exactly one one-sided row
    per submission, filling `$dr_cr` and setting the other side to `0.00`.
    """
    entry = _post(chart, "1100", "4000", "1000")
    assert entry.lines.count() == 2
    assert entry.total_debit == entry.total_credit

    with pytest.raises(FinanceError) as exc:
        posting_service.create_entry(
            entry_date=date(2026, 3, 1),
            narration="A legacy-style one-sided posting",
            lines=[{"account": chart["1100"], "debit": Decimal("1000")}],
        )
    assert exc.value.code == "entry_needs_two_lines"


def test_parity_the_ledger_always_balances(chart, period):
    """
    **Improve** on MKS. A trial balance that does not balance means corruption.
    Legacy's could neither pass nor fail this: it never read the ledger.
    """
    _post(chart, "1100", "4000", "5000")
    _post(chart, "5300", "1100", "1200", on=date(2026, 4, 1))
    _post(chart, "1200", "4000", "800", on=date(2026, 5, 1))
    _post(chart, "1000", "1200", "300", on=date(2026, 6, 1))

    result = ledger_service.trial_balance()
    assert result["balanced"]

    # And the same invariant straight from the lines, independent of the report.
    totals = JournalLine.objects.filter(
        entry__status__in=IN_LEDGER_STATUSES
    ).aggregate(d=Sum("debit"), c=Sum("credit"))
    assert totals["d"] == totals["c"]


# ------------------------------------------------------------- no stored state


def test_parity_no_balance_is_stored_on_a_line():
    """
    **Deprecate** MKS. Every `cashbook` and `journal` row carried
    `balance varchar(100)`, set to `$debit - $credit` — the line's own signed
    amount, not a running total, and stale the instant anything earlier changed.
    """
    field_names = {f.name for f in JournalLine._meta.get_fields()}
    assert "balance" not in field_names


def test_parity_a_reconciliation_stores_no_computed_columns():
    """
    **Deprecate** MKS. `bankrec` held eight pre-computed `varchar(10)` columns:
    `cbb_dr`, `cbb_cr`, `tu_dr`, `tu_cr`, `rbb_dr`, `rbb_cr`, `diff_dr`,
    `diff_cr`.
    """
    field_names = {f.name for f in BankReconciliation._meta.get_fields()}
    for legacy_column in ("cbb_dr", "cbb_cr", "tu_dr", "tu_cr", "rbb_dr", "diff_dr"):
        assert legacy_column not in field_names
    assert "statement_balance" in field_names


def test_parity_the_cash_book_is_not_a_second_table(chart, period, bank):
    """
    **Deprecate** MKS. `cashbook` duplicated every column of `journal` and added
    six more, so cash movements lived in one table and the rest of the ledger in
    another with nothing keeping them consistent.
    """
    _post(chart, "1100", "4000", "1000")
    cash_book = ledger_service.cash_book(bank)
    ledger = ledger_service.general_ledger(bank)
    assert cash_book == ledger


# ---------------------------------------------------------------- immutability


def test_parity_a_posted_entry_is_corrected_by_reversal_not_deletion(chart, period):
    """
    **Deprecate** MKS. `Cashbook_model::add()` did an `UPDATE` when an id was
    present, and the controllers exposed outright `delete($id)`, so a signed-off
    trial balance could silently change.
    """
    entry = _post(chart, "1100", "4000", "1000")
    with pytest.raises(FinanceError):
        posting_service.delete_draft(entry=entry)

    reversal = posting_service.reverse_entry(entry=entry)
    entry.refresh_from_db()
    assert entry.status == EntryStatus.REVERSED
    assert JournalEntry.objects.filter(pk=entry.pk).exists(), "the original survives"
    assert reversal.reverses_id == entry.pk


def test_parity_a_closed_period_cannot_be_posted_into(chart, period):
    """
    **Improve** on MKS. `bankrec_yrperiod` was a list of year strings with an
    `active` flag that only filtered a dropdown; no transaction referenced it, so
    nothing prevented backdating into a finalised year.
    """
    posting_service.close_period(period=period)
    with pytest.raises(FinanceError) as exc:
        _post(chart, "1100", "4000", "1000")
    assert exc.value.code == "period_closed"


# ------------------------------------------------------------------- drafts


def test_parity_drafts_are_not_held_in_a_shared_table(chart, period):
    """
    **Deprecate** MKS. In-progress lines lived in `cashbook_temp` and
    `journaltemp` — global tables with **no owning-user column** — so two
    bookkeepers working at once interleaved their lines. `delete_temp()` then ran
    `$this->db->empty_table('journaltemp')`, wiping everyone's work.

    A draft here is a real `JournalEntry` with its own identity, and discarding
    one touches nothing else.
    """
    mine = posting_service.create_entry(
        entry_date=date(2026, 3, 1),
        narration="My draft",
        lines=[
            {"account": chart["1100"], "debit": Decimal("100")},
            {"account": chart["4000"], "credit": Decimal("100")},
        ],
        post=False,
    )
    theirs = posting_service.create_entry(
        entry_date=date(2026, 3, 1),
        narration="Someone else's draft",
        lines=[
            {"account": chart["1000"], "debit": Decimal("50")},
            {"account": chart["4000"], "credit": Decimal("50")},
        ],
        post=False,
    )

    posting_service.delete_draft(entry=mine)
    assert JournalEntry.objects.filter(pk=theirs.pk).exists()


def test_parity_an_entry_is_written_in_one_request(chart, period):
    """
    **Improve** on MKS, which posted one line per HTTP request — so a half-typed
    entry existed as real rows in a shared table between requests.
    """
    entry = posting_service.create_entry(
        entry_date=date(2026, 3, 1),
        narration="Split",
        lines=[
            {"account": chart["1000"], "debit": Decimal("300")},
            {"account": chart["1100"], "debit": Decimal("700")},
            {"account": chart["4000"], "credit": Decimal("1000")},
        ],
    )
    assert entry.lines.count() == 3 and entry.is_balanced


# -------------------------------------------------------------- permissions


def test_parity_finance_has_its_own_permissions(seeded):
    """
    **Deprecate** MKS. `Cashbook`, `Jornal`, `Bankreconciliation`,
    `Gl_accounts_types`, `Glledger_accounts`, `Glsub_accounts`, `Journal_accounts`
    and `Make_deposits` every one gated on `hasPrivilege('class', ...)` — the
    **Academics class** permission. A class teacher could edit the general
    ledger; the Cashier could not open the Cash Book (Blueprint §4.3).
    """
    from apps.accounts.models import PermissionModule, Role

    for code in (
        "finance.account",
        "finance.journal",
        "finance.cashbook",
        "finance.bank_reconciliation",
        "finance.statement",
    ):
        assert PermissionModule.objects.filter(code=code, is_active=True).exists()

    teacher = Role.objects.get(code="teacher")
    assert not teacher.permissions.filter(module__code__startswith="finance.").exists()

    cashier = Role.objects.get(code="cashier")
    assert cashier.permissions.filter(
        module__code="finance.cashbook", can_view=True
    ).exists(), "the Cashier can open the Cash Book — the legacy gap fixed"

    accountant = Role.objects.get(code="accountant")
    assert accountant.permissions.filter(
        module__code="finance.journal", can_add=True
    ).exists()


# --------------------------------------------------- statements read the ledger


def test_parity_statements_are_derived_from_the_ledger(chart, period):
    """
    ★ **Deprecate** MKS. Its trial balance was assembled inside
    `views/admin/financialreport/trialbal.php` — a **1,400-line view file** with
    26 database calls — by re-aggregating fee invoices, customer invoices,
    uniform sales, discounts and fines and hand-assigning each total to a GL
    code. It never consulted the ledger, so it could not agree or disagree with
    it; the two were simply unrelated sets of numbers.
    """
    _post(chart, "1100", "4000", "5000")
    _post(chart, "5300", "1100", "1200", on=date(2026, 4, 1))

    trial = ledger_service.trial_balance()
    income = ledger_service.income_statement(
        date_from=date(2026, 1, 1), date_to=date(2026, 12, 31)
    )
    sheet = ledger_service.balance_sheet(as_of=date(2026, 12, 31))

    # All three read the same lines, so they cannot disagree.
    assert income["total_income"] == Decimal("5000.0000")
    assert income["surplus"] == sheet["retained_surplus"]
    assert trial["balanced"] and sheet["balanced"]


def test_parity_the_multicurrency_conversion_dead_code_is_not_carried_over(chart, period):
    """
    A finding, recorded rather than reproduced.

    `Jornal::index()` queries `bank_rates`, reads `$home_rate` (or
    `$foreign_rate`)… and then does `$converted_amt = $debit;`. **The rate is
    fetched and never used**, and both branches of the `if` are otherwise
    identical. The ledger is kept in a single currency here, and conversion
    happens once at the point of receipt (module 8), where it is pinned.
    """
    field_names = {f.name for f in JournalLine._meta.get_fields()}
    assert "currency" not in field_names, "ledger lines are base currency by definition"

    entry = _post(chart, "1100", "4000", "1000")
    assert entry.lines.first().debit == Decimal("1000.0000")
