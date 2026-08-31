"""
The finance cluster — General Ledger, Journal, Cash Book, Bank Reconciliation.

Built as one app because in double-entry bookkeeping they are one thing: the
cash book is the ledger filtered to cash and bank accounts, and a bank
reconciliation is a statement about ledger lines. Legacy split them into four
modules with duplicated tables and no relationship between them.

What legacy actually had, verified against the code and the production dump:

* **No double entry.** `journal` holds one row per posting with a single
  `debit` and a single `credit` column and one `account varchar(200)`. There is
  no entry grouping lines together and nothing that could make debits equal
  credits. `Jornal::index()` writes one row with `$dr_cr` choosing which column
  to fill and setting the other to `0.00`.
* **Every money column is `varchar`** — `cashbook.debit/credit/balance
  varchar(100)`, `journal` the same, and `bankrec.cbb_dr varchar(10)`, which
  cannot even hold an eight-figure balance.
* **`balance` is stored**, computed as `$debit - $credit` — the line's own signed
  amount, not a running balance, kept in a string column.
* **Accounts are joined by name**: `join('glledger_account', 'cashbook.account =
  glledger_account.name')`. Renaming an account detaches its history.
* **Nothing ever posts to the ledger.** Billing only ever reads it. The trial
  balance is reconstructed inside a 1,400-line *view file* by re-aggregating fees,
  customer invoices, uniform sales, discounts and fines, and hand-assigning them
  to GL codes.
* **Drafts live in global temp tables** (`cashbook_temp`, `journaltemp`) with no
  owning user, and `delete_temp()` runs `empty_table()` — clearing every user's
  work in progress.

None of that is preserved. Balances are derived, entries are balanced and
immutable, and Billing posts to the ledger — see `FinanceSettings` at the foot of
this file for why that posting is a switch rather than unconditional.
"""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

from apps.core.fields import ZERO, MoneyField
from apps.core.models import AuditedModel, TimeStampedModel


class NormalBalance(models.TextChoices):
    DEBIT = "debit", "Debit"
    CREDIT = "credit", "Credit"


class AccountClass(models.TextChoices):
    """
    The five statement classes.

    Legacy's `glaccount_types` was a free-form name list, and
    `glledger_account.account_type` referenced it by **string**, so nothing
    guaranteed an account belonged to a class the statements knew about.
    """

    ASSET = "asset", "Asset"
    LIABILITY = "liability", "Liability"
    EQUITY = "equity", "Equity"
    INCOME = "income", "Income"
    EXPENSE = "expense", "Expense"


#: Which side increases each class. This is what makes a trial balance mean
#: something, and it is the piece legacy had nowhere.
NORMAL_BALANCE_OF = {
    AccountClass.ASSET: NormalBalance.DEBIT,
    AccountClass.EXPENSE: NormalBalance.DEBIT,
    AccountClass.LIABILITY: NormalBalance.CREDIT,
    AccountClass.EQUITY: NormalBalance.CREDIT,
    AccountClass.INCOME: NormalBalance.CREDIT,
}


class AccountType(AuditedModel):
    """
    A named grouping inside a statement class — "Current Assets", "Fee Income".

    Legacy had `glaccount_types` with no class at all, so a report could not tell
    an asset from an expense without a hardcoded list of names.
    """

    name = models.CharField(max_length=100, unique=True)
    account_class = models.CharField(max_length=16, choices=AccountClass.choices)
    description = models.CharField(max_length=250, blank=True)
    sequence = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("account_class", "sequence", "name")

    def __str__(self):
        return self.name

    @property
    def normal_balance(self):
        return NORMAL_BALANCE_OF[AccountClass(self.account_class)]


class Account(AuditedModel):
    """
    One node of the chart of accounts.

    Legacy modelled three fixed levels across `glaccount_types`,
    `glledger_account` and `glsub_account`, linked by name strings. A self
    relation gives the same three levels — or any other depth the school needs —
    with real keys.

    Only leaf accounts are postable. Posting to a parent is what makes a chart of
    accounts stop adding up.
    """

    code = models.CharField(max_length=32, unique=True, db_index=True)
    name = models.CharField(max_length=150)
    type = models.ForeignKey(
        AccountType, on_delete=models.PROTECT, related_name="accounts"
    )
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    description = models.CharField(max_length=250, blank=True)
    #: Cash and bank accounts. The Cash Book is simply the ledger filtered to
    #: these — not a second set of tables holding the same rows again.
    is_cash_account = models.BooleanField(default=False)
    #: Bank accounts can be reconciled against a statement; petty cash cannot.
    is_bank_account = models.BooleanField(default=False)
    currency = models.ForeignKey(
        "schoolsettings.Currency",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="finance_accounts",
        help_text="For cash and bank accounts. Null means the base currency.",
    )

    # ------------------------------------------------------- cash flow (m26)
    #: An expense that reduces the surplus without moving cash — depreciation,
    #: impairment. The cash flow statement adds these back.
    #:
    #: ★ Held as a property of the account. Legacy's reports decided questions
    #: of this shape by matching text: `stripos($supplier['description'],
    #: 'labor')` split cost of sales into labour and materials, and
    #: `strtolower(trim($journal['cashbook'])) === 'sales returns journal'`
    #: decided whether a credit was a sales return. Rename the cashbook and
    #: returns silently stopped being deducted from revenue.
    is_non_cash_charge = models.BooleanField(
        default=False,
        help_text="Depreciation, impairment and similar. Added back in the cash flow.",
    )
    #: Which section of the cash flow statement this account's movement belongs
    #: to. Blank means operating, which is where working capital lives.
    #: `non_cash` is the third state, and it is needed: the contra account of a
    #: non-cash charge (accumulated depreciation) must be excluded from working
    #: capital, or the charge is counted twice — once as the add-back and again
    #: as a movement in assets.
    cash_flow_section = models.CharField(
        max_length=10,
        blank=True,
        choices=[
            ("investing", "Investing"),
            ("financing", "Financing"),
            ("non_cash", "Non-cash (already added back)"),
        ],
        help_text="Blank = operating working capital.",
    )

    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("code",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(is_bank_account=False)
                | models.Q(is_cash_account=True),
                name="bank_account_is_a_cash_account",
            )
        ]
        indexes = [models.Index(fields=("is_cash_account", "is_active"))]

    def __str__(self):
        return f"{self.code} {self.name}"

    @property
    def is_postable(self):
        """Leaf accounts only. A parent exists to total its children."""
        return not self.children.exists()

    @property
    def account_class(self):
        return self.type.account_class

    @property
    def normal_balance(self):
        return self.type.normal_balance


class FiscalPeriod(AuditedModel):
    """
    An accounting period that can be closed.

    Legacy had `bankrec_yrperiod` — a table of year strings with an `active`
    flag, used only to filter a dropdown. Nothing stopped anyone posting into a
    prior year, so a signed-off trial balance could change after the fact.
    """

    academic_year = models.ForeignKey(
        "schoolsettings.AcademicYear",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="fiscal_periods",
    )
    name = models.CharField(max_length=64)
    start_date = models.DateField()
    end_date = models.DateField()
    is_closed = models.BooleanField(default=False)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="periods_closed",
    )

    class Meta:
        ordering = ("-start_date",)
        constraints = [
            models.UniqueConstraint(fields=("name",), name="uniq_fiscal_period_name"),
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="fiscal_period_dates_ordered",
            ),
        ]

    def __str__(self):
        return self.name


class CostCentre(AuditedModel):
    """
    A ledger dimension: *what* a cost or income relates to, beyond which account
    it hits.

    **This is a Blueprint gap, filled deliberately.**

    The Blueprint listed MV Expenses (module 12) as a module under Customers &
    Suppliers. It is not a module — in legacy it is a `varchar(100)` column
    called `mv_expense` on `cashbook` and `supplier_invoice` holding a vehicle
    number, plus two report screens that read it. Building that as its own
    entity would reproduce the mistake at a higher cost: the next request —
    attribute a cost to a department, a project, a building — would need a
    fourth bespoke table and a fifth bespoke report.

    What legacy actually needed was a **dimension on the ledger**. A vehicle is
    one kind of cost centre; a department is another. Analysing spend by any of
    them is then one report, not one per kind.

    Attribution is optional: most postings do not belong to a cost centre, and
    forcing one would be worse than having none.
    """

    class Kind(models.TextChoices):
        VEHICLE = "vehicle", "Vehicle"
        DEPARTMENT = "department", "Department"
        PROJECT = "project", "Project"
        LOCATION = "location", "Location"
        OTHER = "other", "Other"

    code = models.CharField(max_length=32, unique=True, db_index=True)
    name = models.CharField(max_length=150)
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.OTHER)
    description = models.CharField(max_length=250, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("kind", "code")

    def __str__(self):
        return f"{self.code} {self.name}"


class EntryStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    POSTED = "posted", "Posted"
    REVERSED = "reversed", "Reversed"


#: Statuses whose lines are part of the ledger.
#:
#: `REVERSED` belongs here. Reversing an entry does not un-happen it — the
#: original stays in the books and a mirror-image entry offsets it, which is what
#: leaves an audit trail. Excluding the original would remove it *and* add the
#: reversal, taking the amount off twice. Only `DRAFT` is outside the ledger.
IN_LEDGER_STATUSES = (EntryStatus.POSTED, EntryStatus.REVERSED)


class EntrySource(models.TextChoices):
    """Where an entry came from. Legacy had a free-text `module varchar(100)`."""

    MANUAL = "manual", "Manual journal"
    BILLING_INVOICE = "billing_invoice", "Invoice raised"
    BILLING_PAYMENT = "billing_payment", "Payment received"
    BILLING_DISCOUNT = "billing_discount", "Discount applied"
    REVERSAL = "reversal", "Reversal"


class JournalEntry(AuditedModel):
    """
    One balanced transaction. **This is the unit legacy did not have.**

    Debits equal credits across an entry's lines — checked by the service before
    posting, and by a trigger-free invariant that every posted entry is created
    with its lines inside one transaction. A posted entry is immutable: a
    correction is a reversal, never an edit, so the audit trail survives.
    """

    number = models.CharField(max_length=32, unique=True, db_index=True)
    entry_date = models.DateField(db_index=True)
    period = models.ForeignKey(
        FiscalPeriod, on_delete=models.PROTECT, related_name="entries"
    )
    narration = models.CharField(max_length=400)
    reference = models.CharField(max_length=100, blank=True)
    status = models.CharField(
        max_length=16, choices=EntryStatus.choices, default=EntryStatus.DRAFT
    )
    source = models.CharField(
        max_length=24, choices=EntrySource.choices, default=EntrySource.MANUAL
    )
    #: Set when this entry reverses another, and on the original when reversed.
    reverses = models.OneToOneField(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="reversed_by",
    )
    posted_at = models.DateTimeField(null=True, blank=True)
    posted_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="entries_posted",
    )

    class Meta:
        ordering = ("-entry_date", "-id")
        verbose_name_plural = "journal entries"
        indexes = [
            models.Index(fields=("status", "entry_date")),
            models.Index(fields=("source",)),
        ]

    def __str__(self):
        return f"{self.number} — {self.narration[:40]}"

    @property
    def total_debit(self):
        return self.lines.aggregate(t=models.Sum("debit"))["t"] or ZERO

    @property
    def total_credit(self):
        return self.lines.aggregate(t=models.Sum("credit"))["t"] or ZERO

    @property
    def is_balanced(self):
        return self.total_debit == self.total_credit and self.total_debit > ZERO


class JournalLine(TimeStampedModel):
    """
    One side of one entry.

    Exactly one of `debit` and `credit` carries a value — enforced by a check
    constraint, not by convention. Legacy allowed both to be set, both to be
    zero, or either to hold the string "abc".

    There is deliberately no stored balance. Legacy kept `balance varchar(100)`
    on every row, computed as `$debit - $credit`, which is the line's own signed
    amount rather than a running total — and which goes stale the moment any
    earlier row is edited or deleted. Balances here are aggregated on read.
    """

    entry = models.ForeignKey(
        JournalEntry, on_delete=models.CASCADE, related_name="lines"
    )
    account = models.ForeignKey(
        Account, on_delete=models.PROTECT, related_name="lines"
    )
    debit = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    credit = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    description = models.CharField(max_length=400, blank=True)
    sequence = models.PositiveSmallIntegerField(default=0)
    #: Optional analysis dimension — which vehicle, department or project this
    #: line relates to. Legacy carried a `varchar(100)` vehicle number on the
    #: cashbook row and could analyse nothing else.
    cost_centre = models.ForeignKey(
        CostCentre,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="lines",
    )

    class Meta:
        ordering = ("entry", "sequence", "id")
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(debit__gt=0, credit=0) | models.Q(debit=0, credit__gt=0)
                ),
                name="line_is_exactly_one_sided",
            )
        ]
        indexes = [
            models.Index(fields=("account", "entry")),
            models.Index(fields=("cost_centre", "entry")),
        ]

    def __str__(self):
        side = f"Dr {self.debit}" if self.debit else f"Cr {self.credit}"
        return f"{self.account_id} {side}"

    @property
    def signed_amount(self):
        """Debit positive, credit negative."""
        return self.debit - self.credit


class ReconciliationStatus(models.TextChoices):
    OPEN = "open", "Open"
    COMPLETED = "completed", "Completed"


class BankReconciliation(AuditedModel):
    """
    Reconciling a bank account's ledger lines against a bank statement.

    Legacy's `bankrec` stored eight pre-computed columns — `cbb_dr`, `cbb_cr`,
    `tu_dr`, `tu_cr`, `rbb_dr`, `rbb_cr`, `diff_dr`, `diff_cr` — every one a
    `varchar(10)`. Storing the result means it cannot be re-derived, and ten
    characters cannot hold an eight-figure balance with decimals.

    Here only the two inputs are stored: which account, and what the statement
    said. Everything else is computed.
    """

    account = models.ForeignKey(
        Account,
        on_delete=models.PROTECT,
        related_name="reconciliations",
        limit_choices_to={"is_bank_account": True},
    )
    statement_date = models.DateField(db_index=True)
    statement_balance = MoneyField()
    status = models.CharField(
        max_length=16, choices=ReconciliationStatus.choices,
        default=ReconciliationStatus.OPEN,
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reconciliations_completed",
    )
    note = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ("-statement_date", "-id")
        constraints = [
            models.UniqueConstraint(
                fields=("account", "statement_date"),
                name="uniq_reconciliation_per_account_date",
            )
        ]

    def __str__(self):
        return f"{self.account.code} @ {self.statement_date}"


class ReconciliationLine(TimeStampedModel):
    """
    A ledger line marked as cleared on a bank statement.

    One row per cleared line, so "what is still outstanding" is a query rather
    than a number someone typed into `diff_dr`.
    """

    reconciliation = models.ForeignKey(
        BankReconciliation, on_delete=models.CASCADE, related_name="cleared"
    )
    line = models.OneToOneField(
        JournalLine, on_delete=models.PROTECT, related_name="reconciliation_line"
    )
    cleared_on = models.DateField()

    class Meta:
        ordering = ("cleared_on", "id")

    def __str__(self):
        return f"{self.reconciliation_id} ← line {self.line_id}"


class FinanceSettings(models.Model):
    """
    Whether Billing posts to the ledger, and which accounts it uses.

    This is a switch rather than an always-on behaviour, and the default is
    **off**, for one reason: a school that has not yet set up a chart of accounts
    and fiscal periods must not have its invoicing blocked by an accounting
    requirement it has not adopted.

    But when it *is* on, a missing account or period is a hard error, never a
    silent skip — silently not posting is precisely how legacy ended up with a
    ledger that bore no relation to the money collected. Either way,
    `GET /api/v1/finance/gl-integrity/` reports every billing document that has
    no journal entry behind it, so the gap is always visible.
    """

    auto_post_billing = models.BooleanField(
        default=False,
        help_text="Post invoices, payments and discounts to the ledger automatically.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "finance settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return "Finance settings"
