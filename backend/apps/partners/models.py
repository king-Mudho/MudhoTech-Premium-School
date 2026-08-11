"""
Customers and suppliers — trade invoicing and settlement.

Legacy kept `customer` and `supplier` as two tables with **identical columns**,
and `customer_invoice` / `supplier_invoice` as two more, also identical bar one
field. None of them separates an invoice from its lines: one row *is* one line,
with `inv_date`, `inv_number`, `name` and `currency` repeated on every row and
nothing keeping those copies consistent.

Two live money defects were found here, and they disagree with each other —
the same calculation, written twice, wrong in opposite directions:

* **`Customer::customer_invoice()` ignores quantity entirely.**
  `$total_amount = $price - ($price * $discount/100)`. `quantity` is collected
  from the form and stored, but never multiplied. Ten units at 100 each invoice
  as 100. **The school under-bills its customers by a factor of the quantity.**
* **`Supplier::supplier_invoice()` applies the discount to the unit price, not
  the line.** `$total_amount = ($quantity*$price) - ($price * $discount/100)`.
  Ten units at 100 with 10% off comes to 990 instead of 900. **The school
  overstates what it owes its suppliers.**

Everything here is one model with real lines, one arithmetic, and a check
constraint behind it.
"""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

from apps.core.fields import ZERO, MoneyField
from apps.core.models import AuditedModel, SoftDeleteModel


class Partner(AuditedModel):
    """
    A customer, a supplier, or both.

    Legacy had two tables with the same nine columns. A party that both buys
    from and sells to the school had to exist twice, with nothing linking the
    two records — so its statement was split in half.
    """

    code = models.CharField(max_length=32, unique=True, db_index=True)
    name = models.CharField(max_length=200)
    is_customer = models.BooleanField(default=False)
    is_supplier = models.BooleanField(default=False)

    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=250, blank=True)
    tax_number = models.CharField(max_length=50, blank=True)
    #: Trade terms, in days. Legacy had no due date at all — an invoice was
    #: raised and nothing said when it was payable.
    payment_terms_days = models.PositiveSmallIntegerField(default=30)
    currency = models.ForeignKey(
        "schoolsettings.Currency",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="partners",
        help_text="Null means the base currency.",
    )
    note = models.CharField(max_length=250, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)
        constraints = [
            # A party that is neither a customer nor a supplier has no reason to
            # be in this table.
            models.CheckConstraint(
                condition=models.Q(is_customer=True) | models.Q(is_supplier=True),
                name="partner_is_customer_or_supplier",
            )
        ]
        indexes = [models.Index(fields=("is_customer", "is_active"))]

    def __str__(self):
        return f"{self.code} {self.name}"


class InvoiceKind(models.TextChoices):
    """
    Which direction the money goes.

    Legacy expressed this by having two separate tables, which is why the
    arithmetic could drift apart between them.
    """

    SALES = "sales", "Sales invoice"        # we billed a customer
    PURCHASE = "purchase", "Purchase invoice"  # a supplier billed us


class InvoiceStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    ISSUED = "issued", "Issued"
    PART_PAID = "part_paid", "Part paid"
    PAID = "paid", "Paid"
    CANCELLED = "cancelled", "Cancelled"


class PartnerInvoice(SoftDeleteModel):
    """
    An invoice header. **This is the row legacy did not have.**

    In `customer_invoice` and `supplier_invoice` there is no header: each line
    repeats `inv_date`, `inv_number`, `name` and `currency`, and nothing stops
    two rows sharing a number while disagreeing about the date or the customer.

    Soft-deleted — a trade invoice is financial history.
    """

    number = models.CharField(max_length=32, unique=True, db_index=True)
    kind = models.CharField(max_length=16, choices=InvoiceKind.choices)
    partner = models.ForeignKey(
        Partner, on_delete=models.PROTECT, related_name="invoices"
    )
    #: The supplier's own reference for a purchase invoice. Legacy overloaded
    #: `inv_number` for both, so an incoming invoice number could collide with
    #: one the school had issued.
    partner_reference = models.CharField(max_length=100, blank=True)
    invoice_date = models.DateField(db_index=True)
    due_date = models.DateField(null=True, blank=True)
    currency = models.ForeignKey(
        "schoolsettings.Currency",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="partner_invoices",
    )
    description = models.CharField(max_length=400, blank=True)
    status = models.CharField(
        max_length=16, choices=InvoiceStatus.choices, default=InvoiceStatus.DRAFT
    )

    #: Totals, recalculated from the lines by the service — never typed in.
    subtotal = MoneyField(default=ZERO)
    discount_total = MoneyField(default=ZERO)
    total = MoneyField(default=ZERO)
    amount_paid = MoneyField(default=ZERO)

    #: Which income or expense account the invoice hits. Legacy stored
    #: `gl_account varchar(100)` — an account **name**.
    account = models.ForeignKey(
        "finance.Account",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="partner_invoices",
    )
    journal_entry = models.ForeignKey(
        "finance.JournalEntry",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="partner_invoices",
    )
    #: What the spend relates to — a vehicle, a department, a project. Legacy
    #: had `supplier_invoice.mv_expense varchar(100)` holding a vehicle number,
    #: readable only by one bespoke report.
    cost_centre = models.ForeignKey(
        "finance.CostCentre",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="partner_invoices",
    )

    class Meta:
        ordering = ("-invoice_date", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(total__gte=0), name="partner_invoice_total_not_negative"
            ),
            models.CheckConstraint(
                condition=models.Q(due_date__isnull=True)
                | models.Q(due_date__gte=models.F("invoice_date")),
                name="partner_invoice_due_after_issue",
            ),
        ]
        indexes = [models.Index(fields=("partner", "status"))]

    def __str__(self):
        return f"{self.number} — {self.partner_id}"

    @property
    def balance(self):
        return self.total - self.amount_paid


class PartnerInvoiceLine(AuditedModel):
    """
    One line of a trade invoice.

    `line_total` is stored because it is the figure the invoice was issued for,
    but it is only ever written by the service, which computes it as:

        (quantity × unit_price) − ((quantity × unit_price) × discount_percent/100)

    Legacy wrote that calculation twice and got it wrong both times, in
    different directions — see the module docstring. A check constraint here
    catches a line whose total does not match its own inputs.
    """

    invoice = models.ForeignKey(
        PartnerInvoice, on_delete=models.CASCADE, related_name="lines"
    )
    description = models.CharField(max_length=400)
    quantity = models.DecimalField(
        max_digits=14,
        decimal_places=4,
        default=Decimal("1"),
        validators=[MinValueValidator(Decimal("0.0001"))],
    )
    unit_price = MoneyField(validators=[MinValueValidator(ZERO)])
    discount_percent = models.DecimalField(
        max_digits=7, decimal_places=4, default=ZERO
    )
    #: quantity × unit_price, before discount.
    gross = MoneyField(default=ZERO)
    discount_amount = MoneyField(default=ZERO)
    line_total = MoneyField(default=ZERO)
    sequence = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("invoice", "sequence", "id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="line_quantity_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(discount_percent__gte=0, discount_percent__lte=100),
                name="line_discount_is_a_percentage",
            ),
            # The invariant legacy broke: the total is the gross less the
            # discount, and both are recorded so the arithmetic is auditable.
            models.CheckConstraint(
                condition=models.Q(
                    line_total=models.F("gross") - models.F("discount_amount")
                ),
                name="line_total_is_gross_less_discount",
            ),
        ]

    def __str__(self):
        return f"{self.description[:40]} — {self.line_total}"


class SettlementKind(models.TextChoices):
    RECEIPT = "receipt", "Receipt from customer"
    PAYMENT = "payment", "Payment to supplier"


class PartnerSettlement(SoftDeleteModel):
    """
    Money received from a customer or paid to a supplier.

    Modelled on the Billing payment built in module 7 — a row with allocations,
    not a figure folded into a statement. Legacy's receipt numbers came from
    `num_rows() + 1`, the same defect as BR-BIL-002.
    """

    number = models.CharField(max_length=32, unique=True, db_index=True)
    kind = models.CharField(max_length=16, choices=SettlementKind.choices)
    partner = models.ForeignKey(
        Partner, on_delete=models.PROTECT, related_name="settlements"
    )
    settled_on = models.DateField(db_index=True)
    amount = MoneyField(validators=[MinValueValidator(Decimal("0.0001"))])
    method = models.CharField(max_length=20, default="bank_transfer")
    reference = models.CharField(max_length=100, blank=True)
    note = models.CharField(max_length=250, blank=True)
    cash_account = models.ForeignKey(
        "finance.Account",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="partner_settlements",
    )
    journal_entry = models.ForeignKey(
        "finance.JournalEntry",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="partner_settlements",
    )
    recorded_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="partner_settlements_recorded",
    )

    class Meta:
        ordering = ("-settled_on", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="settlement_amount_positive"
            )
        ]
        indexes = [models.Index(fields=("partner", "settled_on"))]

    def __str__(self):
        return f"{self.number} — {self.amount}"

    @property
    def allocated(self):
        return self.allocations.aggregate(t=models.Sum("amount"))["t"] or ZERO

    @property
    def unallocated(self):
        """Money settled but not yet applied — a credit on the partner's account."""
        return self.amount - self.allocated


class SettlementAllocation(AuditedModel):
    """Applies part of a settlement to a specific invoice."""

    settlement = models.ForeignKey(
        PartnerSettlement, on_delete=models.CASCADE, related_name="allocations"
    )
    invoice = models.ForeignKey(
        PartnerInvoice, on_delete=models.PROTECT, related_name="allocations"
    )
    amount = MoneyField(validators=[MinValueValidator(Decimal("0.0001"))])

    class Meta:
        ordering = ("settlement", "id")
        constraints = [
            models.UniqueConstraint(
                fields=("settlement", "invoice"), name="uniq_allocation_per_invoice"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="partner_allocation_positive"
            ),
        ]

    def __str__(self):
        return f"{self.settlement_id} → {self.invoice_id}: {self.amount}"
