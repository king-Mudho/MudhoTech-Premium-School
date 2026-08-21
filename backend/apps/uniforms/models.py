"""
The uniform shop — catalogue, point of sale, and learner accounts.

★ **Three defects in the money path**, all in `Uniformpos::index()`:

1. **The change is the unit price minus a literal zero.**

       $customer_change = $sellingprice - 0;
       ...
       'balance' => $customer_change

   `balance` on every sale is the selling price of **one** unit. It is neither
   the change due nor an outstanding balance, and it ignores both the quantity
   and what the customer actually handed over.

2. **The sale total is never computed.** `'amount' => $amountpaid` stores
   whatever the form posted. `quantity × sellingprice` happens nowhere, so five
   shirts are recorded at whatever figure was typed.

3. **`'payment' => 0` is hardcoded**, despite the form loading a payment-method
   picker and `add()` reading `post('payment')`.

The rest:

* **Money has no cents where it is not text.** `uniformstatement.debit`,
  `.credit` and `.balance` are `decimal(10,0)`; `unifreceipting.amount` is
  `decimal(11,0)` and `.total_amount` `decimal(10,0)` — **zero decimal places**.
  Where it is text: `uniformitem.costprice`, `.sellingprice`, `.quantity` are
  `varchar(200)`, and `uniformpos.amount`, `.balance` are `varchar(255)`.
* `unifreceipttemp.total_amount int(11)` while `unifreceipting.total_amount` is
  `decimal(10,0)` — **the draft table types the same field differently from the
  real one**.
* **No stock check on a sale.** `$leftquantity = $quantity2 - $quantityuser;` is
  written straight back, so selling more than is held stores a negative — and
  **19 rows of the live `unif_stock_level` are negative**, down to `-85`.
* **Every outbound movement is written twice.** `unif_stock_mvmnt` holds each
  sale as a pair of rows differing only in how the balance was formatted:

      (3, '2025-01-04', 'YT28', ..., 57, '-38.00'),
      (4, '2025-01-04', 'YT28', ..., 57, '-38'),

  The one inbound row in the data (a supplier receipt) is written once, so the
  duplication hits sales alone. `balance varchar(255)` is what makes the two
  formats possible.
* **No transaction.** The sale is inserted and stock updated in two unguarded
  statements.
* `uniformitem` is a hand-rolled EAV — six `varchar` group/value pairs for size,
  style, colour and gender — and conflates the catalogue with its stock.
* `uniformpostemp` and `unifreceipttemp` are global draft tables with no owning
  user (BR-FIN-005), and `uniformpostemp` carries `discount` and `cost` columns
  that `uniformpos` does not, so committing a draft **loses both**.
* Dead columns: `uniformpos.negativequantity` and `uniformitem.studentid` — a
  student id on a *catalogue item* — are referenced nowhere in the application.
* **Money as an integer, in a third place.** `uniformposrec.amount`, `.balance`,
  `.total_amount` and `.discount` are all `int(25)`; `unif_stock_mgnt.profit_loss`
  is `int(255)`. Between `varchar`, `decimal(10,0)` and `int`, the module stores
  money three different ways and none of them can hold a cent.
* `unif_stock_level.qnty_on_hand` is a denormalised `int` that nothing forces to
  agree with `unif_stock_mvmnt`, and `uniform_values` has a column named
  `values` — a reserved word — beside one named `groups`.
* **24 of the module's 36 permission checks borrow another module's code** — 18
  on Academics `class`, 4 on `section`, 2 on `types`. That is why the Cashier's
  granted uniform permissions had no effect (Blueprint §4.3). The sale itself
  happens inside `index()`, gated on `can_view`.

Stock, cost and valuation are not rebuilt here: a sellable uniform variant *is*
an `inventory.Item`, so module 15's movements, negative-stock guard and
valuation apply unchanged.
"""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

from apps.core.fields import ZERO, MoneyField
from apps.core.models import AuditedModel, SoftDeleteModel


class UniformProduct(AuditedModel):
    """
    A garment the shop sells — "Grey shorts", "House shirt".

    Variants hang off this. Legacy had no product level at all: every size and
    colour was its own `uniformitem` row with the attributes repeated as
    `varchar` group/value pairs.
    """

    code = models.CharField(max_length=32, unique=True, db_index=True)
    name = models.CharField(max_length=200)
    description = models.CharField(max_length=400, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("code",)

    def __str__(self):
        return f"{self.code} {self.name}"


class Gender(models.TextChoices):
    ANY = "any", "Any"
    BOY = "boy", "Boys"
    GIRL = "girl", "Girls"


class UniformVariant(AuditedModel):
    """
    One sellable version of a product — a size, a colour, a cut.

    ★ Each variant **is** an `inventory.Item`. Stock, cost, valuation, the
    negative-stock guard and the movement ledger all come from module 15 rather
    than being rebuilt: legacy kept `quantity` and `originalqnty` on the item
    master as `varchar(200)`, with a parallel stock system that no other module
    could see.

    The attributes are real fields with a constrained gender, not four
    `group`/`value` `varchar` pairs.
    """

    product = models.ForeignKey(
        UniformProduct, on_delete=models.PROTECT, related_name="variants"
    )
    #: The stock-keeping item. Everything about *holding* it lives there.
    item = models.OneToOneField(
        "inventory.Item", on_delete=models.PROTECT, related_name="uniform_variant"
    )
    size = models.CharField(max_length=32, blank=True)
    colour = models.CharField(max_length=32, blank=True)
    style = models.CharField(max_length=32, blank=True)
    gender = models.CharField(max_length=8, choices=Gender.choices, default=Gender.ANY)
    #: What the shop charges. Cost lives on the item; these are different numbers
    #: and legacy stored both as `varchar(200)` on one row.
    selling_price = MoneyField(validators=[MinValueValidator(ZERO)])
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("product__code", "size", "colour")
        constraints = [
            models.UniqueConstraint(
                fields=("product", "size", "colour", "style", "gender"),
                name="uniq_variant_per_product",
            )
        ]

    def __str__(self):
        bits = [self.product.name, self.size, self.colour, self.style]
        return " ".join(b for b in bits if b)

    @property
    def label(self):
        return str(self)


class SaleStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    COMPLETED = "completed", "Completed"
    VOIDED = "voided", "Voided"


class UniformSale(SoftDeleteModel):
    """
    One transaction at the counter.

    A draft is a real sale owned by whoever started it — legacy held drafts in
    `uniformpostemp`, a global table with no owning user, and committing one
    silently dropped the `discount` and `cost` columns the real table lacked.

    Soft-deleted: a completed sale is a financial record.
    """

    number = models.CharField(max_length=32, unique=True, db_index=True)
    #: Who bought it. Null for a cash sale to someone who is not a learner.
    learner = models.ForeignKey(
        "learners.Learner",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="uniform_sales",
    )
    customer_name = models.CharField(max_length=200, blank=True)
    store = models.ForeignKey(
        "inventory.Store", on_delete=models.PROTECT, related_name="uniform_sales"
    )
    sold_on = models.DateField(db_index=True)
    status = models.CharField(
        max_length=16, choices=SaleStatus.choices, default=SaleStatus.DRAFT
    )

    #: All computed from the lines by the service — never posted by a client.
    subtotal = MoneyField(default=ZERO)
    discount_total = MoneyField(default=ZERO)
    total = MoneyField(default=ZERO)
    #: What the customer handed over. Legacy conflated this with the total.
    amount_tendered = MoneyField(default=ZERO)
    #: Money still owed — a sale can go on the learner's account.
    amount_paid = MoneyField(default=ZERO)

    payment_method = models.CharField(max_length=20, blank=True)
    note = models.CharField(max_length=250, blank=True)

    sold_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="uniform_sales_made",
    )
    journal_entry = models.ForeignKey(
        "finance.JournalEntry",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="uniform_sales",
    )

    class Meta:
        ordering = ("-sold_on", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(total__gte=0), name="uniform_sale_total_not_negative"
            ),
            # A sale is to a learner or to a named walk-in, never to nobody.
            models.CheckConstraint(
                condition=models.Q(learner__isnull=False) | ~models.Q(customer_name=""),
                name="uniform_sale_has_a_customer",
            ),
        ]
        indexes = [models.Index(fields=("learner", "status"))]

    def __str__(self):
        return self.number

    @property
    def balance(self):
        """What is still owed on this sale."""
        return self.total - self.amount_paid

    @property
    def change_due(self):
        """
        ★ Change is what was handed over less what is owed — never the unit
        price of one item, which is what legacy stored.
        """
        change = self.amount_tendered - self.total
        return change if change > ZERO else ZERO


class UniformSaleLine(AuditedModel):
    """
    One garment on one sale.

    `line_total` is stored because it is what the customer was charged, but only
    the service writes it, as `(quantity × unit_price) − discount`. Legacy never
    multiplied by quantity at all.
    """

    sale = models.ForeignKey(
        UniformSale, on_delete=models.CASCADE, related_name="lines"
    )
    variant = models.ForeignKey(
        UniformVariant, on_delete=models.PROTECT, related_name="sale_lines"
    )
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    #: Copied at the time of sale, so a later price change cannot restate it.
    unit_price = MoneyField(validators=[MinValueValidator(ZERO)])
    discount_amount = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    line_total = MoneyField(default=ZERO)
    #: What it cost the school, for the margin legacy could not report.
    unit_cost = MoneyField(default=ZERO)

    class Meta:
        ordering = ("sale", "id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="uniform_line_quantity_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    line_total=models.F("quantity") * models.F("unit_price")
                    - models.F("discount_amount")
                ),
                name="uniform_line_total_is_qty_times_price_less_discount",
            ),
        ]

    def __str__(self):
        return f"{self.quantity} x {self.variant_id}"


class UniformPayment(SoftDeleteModel):
    """
    Money received against a learner's uniform account.

    Legacy's `unifreceipting` stored `amount decimal(11,0)` — no cents — and kept
    its drafts in `unifreceipttemp`, which typed `total_amount` as `int(11)`
    while the real table used `decimal(10,0)`.
    """

    number = models.CharField(max_length=32, unique=True, db_index=True)
    learner = models.ForeignKey(
        "learners.Learner", on_delete=models.PROTECT, related_name="uniform_payments"
    )
    received_on = models.DateField(db_index=True)
    amount = MoneyField(validators=[MinValueValidator(Decimal("0.0001"))])
    method = models.CharField(max_length=20, default="cash")
    reference = models.CharField(max_length=100, blank=True)
    note = models.CharField(max_length=250, blank=True)

    received_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="uniform_payments_received",
    )
    journal_entry = models.ForeignKey(
        "finance.JournalEntry",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="uniform_payments",
    )

    class Meta:
        ordering = ("-received_on", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="uniform_payment_positive"
            )
        ]
        indexes = [models.Index(fields=("learner", "received_on"))]

    def __str__(self):
        return f"{self.number} — {self.amount}"


class SaleAllocation(AuditedModel):
    """
    Applies part of a payment to a specific sale.

    The same shape as the Billing allocation from module 7 — legacy folded a
    receipt straight into `uniformstatement` as a row, so it could not be tied to
    what it settled.
    """

    payment = models.ForeignKey(
        UniformPayment, on_delete=models.CASCADE, related_name="allocations"
    )
    sale = models.ForeignKey(
        UniformSale, on_delete=models.PROTECT, related_name="allocations"
    )
    amount = MoneyField(validators=[MinValueValidator(Decimal("0.0001"))])

    class Meta:
        ordering = ("payment", "id")
        constraints = [
            models.UniqueConstraint(
                fields=("payment", "sale"), name="uniq_uniform_allocation_per_sale"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="uniform_allocation_positive"
            ),
        ]

    def __str__(self):
        return f"{self.payment_id} -> {self.sale_id}"
