"""
Fixed assets — register, depreciation, disposal.

Legacy spread this across six controllers and six tables. Every money column is
`varchar` (BR-FIN-002) and every date is `varchar`, but the serious finding is
about the depreciation calculation itself.

**Blueprint correction — BR-FIN-006.**

The Blueprint recorded depreciation as *data-driven* and decided to **Preserve**
that design, noting the calculation site as UNKNOWN-2. The site is
`Book_depreciation::calculate()`, and having read it, Preserve is the wrong
decision:

* The method is **never used**. `dpmethod` is written onto the row, but nothing
  reads `depreciation_basis`, `percentage`, `no_of_years`, `total_units` or
  `initial_percentage`. Straight Line, Reducing Balance and Units of Production
  all produce an identical number. The data-driven design has no effect at all.
* The arithmetic is dimensionally incoherent. `$amount` is a *per-day* rate
  (`(cost − residual) / days`), and then `$currentperiod = $amount / 30` divides
  a daily rate by thirty — a monthly figure would multiply. `$currentyear =
  $currentperiod * 12` then yields the daily rate × 0.4.
* `$days` is the time **elapsed since purchase**, not the asset's useful life, so
  the charge depends on when somebody happens to run the screen. Run it later
  and the asset depreciates more slowly.
* `$prioryears = $currentyear` — prior years is a copy of the current year.
* `$initial_allowance` and `$impairements` are hardcoded to `0` and never
  computed, despite `initial_percentage` existing in the methods table.
* Nothing caps the charge at the residual value, so an asset depreciates past
  its scrap value indefinitely.
* `$days` is zero when the start date equals the purchase date — a division by
  zero.
* Each run **inserts a new row** and supersedes nothing, so `book_depreciation`
  accumulates contradictory answers for the same asset.

So the decision here is **Deprecate**, not Preserve: the methods are
re-implemented as real, tested calculations, and the register posts to the
General Ledger built in module 9 — which legacy never did either, despite
`assettypes` carrying `accum_dep` and `dep_expenses` as GL account *name*
strings.
"""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

from apps.core.fields import ZERO, MoneyField
from apps.core.models import AuditedModel, SoftDeleteModel, TimeStampedModel


class DepreciationBasis(models.TextChoices):
    """
    How a charge is calculated.

    Legacy stored this as `depreciation_basis varchar(200)` free text and then
    ignored it entirely.
    """

    STRAIGHT_LINE = "straight_line", "Straight line"
    REDUCING_BALANCE = "reducing_balance", "Reducing balance"
    UNITS_OF_PRODUCTION = "units_of_production", "Units of production"


class DepreciationMethod(AuditedModel):
    """
    A named depreciation policy.

    The parameters are typed and each basis states which of them it uses, so a
    method cannot be half-configured in a way the calculation silently ignores.
    """

    name = models.CharField(max_length=120, unique=True)
    basis = models.CharField(max_length=24, choices=DepreciationBasis.choices)
    #: Straight line and reducing balance. Percent per year, e.g. 12.5000.
    annual_rate = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Percent per year. Reducing balance requires this.",
    )
    #: Straight line may be expressed as a life instead of a rate.
    useful_life_years = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Straight line: life in years."
    )
    #: Units of production.
    total_units = models.DecimalField(
        max_digits=18,
        decimal_places=4,
        null=True,
        blank=True,
        help_text="Units of production: expected lifetime output.",
    )
    #: A first-year allowance, as a percentage of cost.
    initial_allowance_percent = models.DecimalField(
        max_digits=7, decimal_places=4, default=ZERO
    )
    description = models.CharField(max_length=250, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)
        constraints = [
            # Each basis needs its own parameter. Legacy let every column be
            # blank because nothing read them.
            models.CheckConstraint(
                condition=(
                    ~models.Q(basis="reducing_balance")
                    | models.Q(annual_rate__isnull=False)
                ),
                name="reducing_balance_needs_a_rate",
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(basis="units_of_production")
                    | models.Q(total_units__isnull=False)
                ),
                name="units_of_production_needs_total_units",
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(basis="straight_line")
                    | models.Q(annual_rate__isnull=False)
                    | models.Q(useful_life_years__isnull=False)
                ),
                name="straight_line_needs_a_rate_or_a_life",
            ),
        ]

    def __str__(self):
        return self.name


class AssetCategory(AuditedModel):
    """
    A class of asset, and the three ledger accounts its postings use.

    Legacy's `assettypes` held `accum_dep`, `dep_expenses`, `revaluation`,
    `insurance`, `tax_dep` and `book_dep` as `varchar(200)` **account name
    strings**, with nothing connecting them to `glledger_account` — and nothing
    ever posted, so the link existed only as intent.
    """

    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=150)
    description = models.CharField(max_length=250, blank=True)
    default_method = models.ForeignKey(
        DepreciationMethod,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="categories",
    )
    #: Where the asset's cost sits.
    asset_account = models.ForeignKey(
        "finance.Account",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="asset_categories",
    )
    #: Contra-asset: credited by each depreciation charge.
    accumulated_depreciation_account = models.ForeignKey(
        "finance.Account",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="accumulated_depreciation_categories",
    )
    #: Expense: debited by each depreciation charge.
    depreciation_expense_account = models.ForeignKey(
        "finance.Account",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="depreciation_expense_categories",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("code",)
        verbose_name_plural = "asset categories"

    def __str__(self):
        return f"{self.code} {self.name}"

    @property
    def is_postable(self):
        """Whether this category has enough account wiring to post to the GL."""
        return bool(
            self.accumulated_depreciation_account_id
            and self.depreciation_expense_account_id
        )


class AssetStatus(models.TextChoices):
    IN_USE = "in_use", "In use"
    DISPOSED = "disposed", "Disposed"
    WRITTEN_OFF = "written_off", "Written off"


class Asset(SoftDeleteModel):
    """
    One item in the register.

    Soft-deleted, because an asset carries depreciation history and ledger
    postings. Legacy's `Asset::delete()` was a hard delete — and
    `Asset::edit()` had **no permission check at all**.
    """

    code = models.CharField(max_length=64, unique=True, db_index=True)
    name = models.CharField(max_length=200)
    description = models.CharField(max_length=400, blank=True)
    category = models.ForeignKey(
        AssetCategory, on_delete=models.PROTECT, related_name="assets"
    )
    #: Sub-assets roll up to a master asset — legacy's `master_asset varchar(200)`,
    #: which was a name string.
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="components"
    )

    serial_number = models.CharField(max_length=100, blank=True)
    units = models.PositiveIntegerField(default=1)

    purchase_date = models.DateField(db_index=True)
    #: The date depreciation starts. Usually the purchase date, but an asset
    #: bought in December and commissioned in February should not be charged for
    #: December and January.
    in_service_date = models.DateField()
    cost = MoneyField(validators=[MinValueValidator(Decimal("0.0001"))])
    residual_value = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    insured_value = MoneyField(null=True, blank=True)
    replacement_cost = MoneyField(null=True, blank=True)

    method = models.ForeignKey(
        DepreciationMethod,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="assets",
        help_text="Overrides the category default. Null means no depreciation.",
    )
    #: Units of production only — output recorded so far is on the charges.
    department = models.ForeignKey(
        "staff.Department",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="assets",
    )
    custodian = models.ForeignKey(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="assets_held",
    )
    location = models.CharField(max_length=150, blank=True)
    supplier = models.CharField(max_length=150, blank=True)

    status = models.CharField(
        max_length=16, choices=AssetStatus.choices, default=AssetStatus.IN_USE
    )

    #: The entry that put this asset's cost onto the balance sheet.
    #:
    #: Set when the category is wired to the ledger. It matters because
    #: depreciation credits accumulated depreciation and disposal credits the
    #: asset account — both of which only make sense if the cost was debited
    #: there in the first place. Without this, an asset account could only ever
    #: go negative. Legacy never posted anything, so the question never arose.
    acquisition_entry = models.ForeignKey(
        "finance.JournalEntry",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="assets_acquired",
    )

    class Meta:
        ordering = ("code",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cost__gt=0), name="asset_cost_positive"
            ),
            # An asset cannot be worth less than nothing at the end of its life,
            # and residual above cost would make every charge negative.
            models.CheckConstraint(
                condition=models.Q(residual_value__lte=models.F("cost")),
                name="residual_not_above_cost",
            ),
            models.CheckConstraint(
                condition=models.Q(in_service_date__gte=models.F("purchase_date")),
                name="in_service_on_or_after_purchase",
            ),
        ]
        indexes = [models.Index(fields=("status", "category"))]

    def __str__(self):
        return f"{self.code} {self.name}"

    @property
    def effective_method(self):
        return self.method or self.category.default_method

    @property
    def depreciable_amount(self):
        """What can be written off in total: cost less what it will be worth."""
        return self.cost - self.residual_value


class DepreciationRunStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    POSTED = "posted", "Posted"


class DepreciationRun(AuditedModel):
    """
    One depreciation period across the whole register.

    Legacy had no notion of a run: `Book_depreciation::calculate($id)` worked on
    one asset at a time and inserted a fresh row each time it was pressed,
    superseding nothing — so `book_depreciation` accumulated contradictory
    answers for the same asset with no way to tell which was current.
    """

    period_start = models.DateField()
    period_end = models.DateField(db_index=True)
    status = models.CharField(
        max_length=16,
        choices=DepreciationRunStatus.choices,
        default=DepreciationRunStatus.DRAFT,
    )
    note = models.CharField(max_length=250, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    posted_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="depreciation_runs_posted",
    )
    #: The GL entry this run produced. Legacy posted nothing.
    journal_entry = models.ForeignKey(
        "finance.JournalEntry",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="depreciation_runs",
    )

    class Meta:
        ordering = ("-period_end",)
        constraints = [
            models.UniqueConstraint(
                fields=("period_start", "period_end"), name="uniq_depreciation_period"
            ),
            models.CheckConstraint(
                condition=models.Q(period_end__gte=models.F("period_start")),
                name="depreciation_period_dates_ordered",
            ),
        ]

    def __str__(self):
        return f"Depreciation {self.period_start} → {self.period_end}"


class DepreciationCharge(TimeStampedModel):
    """
    What one asset was charged in one run.

    Opening and closing accumulated depreciation are stored *as at the run*,
    because a run is a historical fact once posted — unlike legacy's `nbv`,
    which was recomputed from scratch every time and stored in a `varchar(100)`.
    """

    run = models.ForeignKey(
        DepreciationRun, on_delete=models.CASCADE, related_name="charges"
    )
    asset = models.ForeignKey(
        Asset, on_delete=models.PROTECT, related_name="depreciation_charges"
    )
    #: Copied from the asset at run time — the policy in force then, not now.
    method = models.ForeignKey(
        DepreciationMethod, on_delete=models.PROTECT, related_name="charges"
    )
    opening_accumulated = MoneyField(default=ZERO)
    amount = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    closing_accumulated = MoneyField(default=ZERO)
    #: Units of production only.
    units_used = models.DecimalField(
        max_digits=18, decimal_places=4, null=True, blank=True
    )

    class Meta:
        ordering = ("run", "asset__code")
        constraints = [
            models.UniqueConstraint(
                fields=("run", "asset"), name="uniq_charge_per_asset_per_run"
            )
        ]
        indexes = [models.Index(fields=("asset", "run"))]

    def __str__(self):
        return f"{self.asset_id} @ {self.amount}"

    @property
    def net_book_value(self):
        return self.asset.cost - self.closing_accumulated


class DisposalKind(models.TextChoices):
    SALE = "sale", "Sold"
    SCRAP = "scrap", "Scrapped"
    WRITE_OFF = "write_off", "Written off"


class AssetDisposal(AuditedModel):
    """
    Taking an asset off the register.

    Legacy had no disposal at all — `Asset::delete($id)` hard-deleted the row,
    taking its history with it and leaving the ledger (had anything ever posted
    to it) permanently overstated.
    """

    asset = models.OneToOneField(
        Asset, on_delete=models.PROTECT, related_name="disposal"
    )
    kind = models.CharField(max_length=16, choices=DisposalKind.choices)
    disposal_date = models.DateField(db_index=True)
    proceeds = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    #: Snapshot at disposal, so the gain or loss can always be re-explained:
    #: accumulated depreciation **and** impairment, both credited to the
    #: category's accumulated depreciation account (BR-FAS-018).
    accumulated_at_disposal = MoneyField(default=ZERO)
    note = models.CharField(max_length=250, blank=True)
    journal_entry = models.ForeignKey(
        "finance.JournalEntry",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="asset_disposals",
    )

    class Meta:
        ordering = ("-disposal_date",)

    def __str__(self):
        return f"{self.asset_id} disposed {self.disposal_date}"

    @property
    def net_book_value(self):
        return self.asset.cost - self.accumulated_at_disposal

    @property
    def gain_or_loss(self):
        """Positive is a gain. Proceeds above what the books say it was worth."""
        return self.proceeds - self.net_book_value


class AssetImpairment(AuditedModel):
    """
    An asset written down below its carrying amount.

    ★ Module 10 recorded that legacy's `$impairements` was **hardcoded to `0`
    and never computed**, and legacy's "Asset Impairments" report was the
    balance-sheet view copy-pasted with no data behind it. So impairment existed
    as a menu entry and a variable set to zero, and nowhere else.

    An impairment is a real, non-reversing charge: the asset's recoverable
    amount has fallen below what the books say it is worth, and the difference
    is recognised as a loss now rather than spread over the remaining life.

    Posted like depreciation — `Dr Impairment Loss / Cr Accumulated
    Depreciation` — so it flows into the cash flow statement as a non-cash
    charge without any special case.
    """

    asset = models.ForeignKey(
        Asset, on_delete=models.PROTECT, related_name="impairments"
    )
    impairment_date = models.DateField(db_index=True)
    #: What the asset is now judged to be worth.
    recoverable_amount = MoneyField(validators=[MinValueValidator(ZERO)])
    #: Carrying amount at the moment of the write-down, snapshotted so the loss
    #: can always be re-explained. Legacy stored no snapshot of anything.
    carrying_amount = MoneyField(default=ZERO)
    #: `carrying_amount − recoverable_amount`, stored because it is what was
    #: posted, and a later depreciation run must not change history.
    loss = MoneyField(default=ZERO)
    reason = models.CharField(max_length=300)
    journal_entry = models.ForeignKey(
        "finance.JournalEntry",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="asset_impairments",
    )

    class Meta:
        ordering = ("-impairment_date", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(loss__gte=ZERO),
                name="impairment_loss_not_negative",
            ),
        ]
        indexes = [models.Index(fields=("asset", "impairment_date"))]

    def __str__(self):
        return f"{self.asset_id} impaired {self.impairment_date}"
