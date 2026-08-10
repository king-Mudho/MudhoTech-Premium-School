"""
Billing: fee structure, invoicing, payments and allocation.

This is the module the whole Phase 1 audit pointed at. Legacy reference
(re-verified during Protocol Step 1):

| Legacy                     | Here                | Note |
|----------------------------|---------------------|------|
| `feecategory`              | FeeCategory         | |
| `feetype`                  | FeeType             | |
| `fee_groups`               | FeeStructure        | + fee_session_groups, now term-scoped |
| `fee_groups_feetype`       | FeeStructureLine    | |
| `student_fees_master`      | Invoice             | `amount` was float(10,2) |
| `student_fees_deposite`    | Payment + Allocation| **was a JSON blob** |
| `fees_discounts`           | Discount            | |
| `student_fees_discounts`   | InvoiceDiscount     | `payment_id` was a string pseudo-FK |

The defect that shapes everything here — BR-BIL-001. Legacy stored every payment
against a fee as an entry inside a JSON object in
`student_fees_deposite.amount_detail` (a TEXT column), keyed by an incrementing
`inv_no`. Consequences that all disappear once payments are rows:

* No SQL aggregation was possible — no SUM(), so every total was computed in PHP
  or, in 31 view files, inside the view itself.
* Read-modify-write on a TEXT column with no row lock: two concurrent payments
  computed the same `inv_no` and one silently overwrote the other.
* A payment could not be indexed, joined or constrained — which is why
  `student_fees_discounts.payment_id` is a varchar holding "{deposit_id}/{inv_no}",
  a string-encoded pseudo-foreign-key pointing into the blob.

Per owner decision OQ-2, billing is **term-scoped**.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from apps.core.fields import ZERO, MoneyField
from apps.core.models import AuditedModel, SoftDeleteModel


class FeeCategory(AuditedModel):
    """Legacy `feecategory` — a grouping for fee types, e.g. Tuition, Transport."""

    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)
        verbose_name_plural = "fee categories"

    def __str__(self):
        return self.name


class FeeType(AuditedModel):
    """Legacy `feetype` — a chargeable item, e.g. Tuition, Levy, Sports."""

    category = models.ForeignKey(
        FeeCategory,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="fee_types",
    )
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=32, blank=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=("code",),
                condition=~models.Q(code=""),
                name="uniq_fee_type_code_when_set",
            )
        ]

    def __str__(self):
        return self.name


class FeeStructure(AuditedModel):
    """
    A named set of charges for one term, optionally narrowed to a class level.
    Legacy `fee_groups` + `fee_session_groups`.

    BR-BIL-011 (Improve). Legacy scoped fees to the academic *year*
    (`fee_session_groups.session_id`). Per OQ-2 the school bills per term, so the
    structure carries a term and every invoice raised from it inherits that term.
    """

    academic_year = models.ForeignKey(
        "schoolsettings.AcademicYear", on_delete=models.PROTECT, related_name="fee_structures"
    )
    term = models.ForeignKey(
        "schoolsettings.AcademicTerm", on_delete=models.PROTECT, related_name="fee_structures"
    )
    #: Null means the structure applies to every class level.
    class_level = models.ForeignKey(
        "academics.ClassLevel",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="fee_structures",
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("-academic_year__start_date", "term__sequence", "name")
        constraints = [
            models.UniqueConstraint(
                fields=("term", "class_level", "name"),
                name="uniq_fee_structure_per_term_level",
            )
        ]

    def __str__(self):
        scope = self.class_level.name if self.class_level_id else "All classes"
        return f"{self.name} — {self.term} ({scope})"

    def clean(self):
        if self.term_id and self.academic_year_id and self.term.year_id != self.academic_year_id:
            raise ValidationError(
                {"term": "That term does not belong to the selected academic year."}
            )

    @property
    def total(self):
        return sum((line.amount for line in self.lines.all()), ZERO)


class FeeStructureLine(AuditedModel):
    """One charge within a structure. Legacy `fee_groups_feetype`."""

    structure = models.ForeignKey(
        FeeStructure, on_delete=models.CASCADE, related_name="lines"
    )
    fee_type = models.ForeignKey(
        FeeType, on_delete=models.PROTECT, related_name="structure_lines"
    )
    amount = MoneyField(validators=[MinValueValidator(Decimal("0"))])
    due_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ("structure", "fee_type__name")
        constraints = [
            models.UniqueConstraint(
                fields=("structure", "fee_type"), name="uniq_fee_type_per_structure"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gte=0), name="feestructureline_amount_non_negative"
            ),
        ]

    def __str__(self):
        return f"{self.fee_type.name}: {self.amount}"


class DiscountKind(models.TextChoices):
    FIXED = "fixed", "Fixed amount"
    PERCENT = "percent", "Percentage"


class Discount(AuditedModel):
    """
    Legacy `fees_discounts` — which only ever supported a fixed amount.
    Percentage discounts are added because schools routinely grant them
    (staff children, sibling discounts).
    """

    academic_year = models.ForeignKey(
        "schoolsettings.AcademicYear", on_delete=models.PROTECT, related_name="discounts"
    )
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=32, blank=True)
    kind = models.CharField(
        max_length=10, choices=DiscountKind.choices, default=DiscountKind.FIXED
    )
    #: An amount when `kind` is fixed; a percentage (0–100) when percent.
    value = MoneyField(validators=[MinValueValidator(Decimal("0"))])
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=("academic_year", "name"), name="uniq_discount_name_per_year"
            ),
            models.CheckConstraint(
                condition=models.Q(value__gte=0), name="discount_value_non_negative"
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        if self.kind == DiscountKind.PERCENT and self.value > Decimal("100"):
            raise ValidationError({"value": "A percentage discount cannot exceed 100."})


class InvoiceStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    ISSUED = "issued", "Issued"
    PART_PAID = "part_paid", "Partly paid"
    PAID = "paid", "Paid"
    CANCELLED = "cancelled", "Cancelled"


class Invoice(SoftDeleteModel):
    """
    What a learner owes for one term. Legacy `student_fees_master`.

    Never hard-deleted — an invoice is financial history. Cancelling is a status,
    not a delete.
    """

    number = models.CharField(max_length=32, unique=True, db_index=True)
    enrolment = models.ForeignKey(
        "learners.Enrolment", on_delete=models.PROTECT, related_name="invoices"
    )
    academic_year = models.ForeignKey(
        "schoolsettings.AcademicYear", on_delete=models.PROTECT, related_name="invoices"
    )
    term = models.ForeignKey(
        "schoolsettings.AcademicTerm", on_delete=models.PROTECT, related_name="invoices"
    )
    structure = models.ForeignKey(
        FeeStructure,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="invoices",
    )

    issued_on = models.DateField()
    due_on = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=16, choices=InvoiceStatus.choices, default=InvoiceStatus.ISSUED
    )
    note = models.CharField(max_length=250, blank=True)

    #: Denormalised totals, recomputed by the service whenever lines or discounts
    #: change. Legacy could not do this at all — with payments in a JSON blob
    #: there was no way to SUM anything in SQL.
    subtotal = MoneyField()
    discount_total = MoneyField()
    total = MoneyField()

    class Meta:
        ordering = ("-issued_on", "-id")
        constraints = [
            # BR-BIL-015: one invoice per enrolment per term per structure.
            models.UniqueConstraint(
                fields=("enrolment", "term", "structure"),
                name="uniq_invoice_per_enrolment_term_structure",
            ),
        ]
        indexes = [
            models.Index(fields=("term", "status")),
            models.Index(fields=("enrolment", "term")),
        ]

    def __str__(self):
        return f"{self.number} — {self.enrolment.learner.full_name}"

    @property
    def amount_paid(self):
        """
        BR-BIL-004. Legacy's outstanding report read `amount_detail['amount']` at
        the TOP level of the JSON blob — but payments were nested under `inv_no`
        keys, so `isset()` was always false and paid_amount was always 0. Every
        learner appeared to owe the full fee no matter what they had paid.
        Here it is a SUM over real rows.
        """
        return self.allocations.aggregate(total=models.Sum("amount"))["total"] or ZERO

    @property
    def balance(self):
        return self.total - self.amount_paid


class InvoiceLine(AuditedModel):
    """One charge on an invoice. Legacy had no equivalent — the fee was a single amount."""

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    fee_type = models.ForeignKey(
        FeeType, on_delete=models.PROTECT, related_name="invoice_lines"
    )
    description = models.CharField(max_length=200, blank=True)
    amount = MoneyField(validators=[MinValueValidator(Decimal("0"))])

    class Meta:
        ordering = ("invoice", "fee_type__name")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gte=0), name="invoiceline_amount_non_negative"
            )
        ]

    def __str__(self):
        return f"{self.fee_type.name}: {self.amount}"


class InvoiceDiscount(AuditedModel):
    """
    A discount applied to an invoice. Legacy `student_fees_discounts`.

    BR-BIL-006: legacy never actually applied these. `Studentfee::addstudentfee()`
    passed an undefined `$student_fees_discount_id` to `fee_deposit()`, so the
    branch that set `status = 'applied'` never ran.
    """

    invoice = models.ForeignKey(
        Invoice, on_delete=models.CASCADE, related_name="discounts"
    )
    discount = models.ForeignKey(
        Discount, on_delete=models.PROTECT, related_name="applications"
    )
    #: The resolved cash amount, so a later change to the Discount definition
    #: cannot silently restate an issued invoice.
    amount = MoneyField(validators=[MinValueValidator(Decimal("0"))])
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ("invoice", "discount__name")
        constraints = [
            models.UniqueConstraint(
                fields=("invoice", "discount"), name="uniq_discount_per_invoice"
            )
        ]

    def __str__(self):
        return f"{self.discount.name}: -{self.amount}"


class PaymentMethod(models.TextChoices):
    CASH = "cash", "Cash"
    BANK_TRANSFER = "bank_transfer", "Bank transfer"
    MOBILE_MONEY = "mobile_money", "Mobile money"
    CHEQUE = "cheque", "Cheque"
    CARD = "card", "Card"


class Payment(SoftDeleteModel):
    """
    Money received from a learner or guardian. **A row, not a JSON entry.**

    BR-BIL-002. Legacy generated the receipt number as
    `"REC" + sprintf('%04s', COUNT(*) + 1)` — a COUNT, not a MAX. Deleting any
    deposit row made the next receipt collide with an existing one, and two
    concurrent payments produced the same number. Here it comes from a
    row-locked sequence with a unique constraint behind it.

    Never hard-deleted — a receipt is financial history.
    """

    number = models.CharField(max_length=32, unique=True, db_index=True)
    learner = models.ForeignKey(
        "learners.Learner", on_delete=models.PROTECT, related_name="payments"
    )
    received_on = models.DateField()
    amount = MoneyField(validators=[MinValueValidator(Decimal("0.0001"))])
    method = models.CharField(
        max_length=20, choices=PaymentMethod.choices, default=PaymentMethod.CASH
    )
    reference = models.CharField(max_length=100, blank=True)
    note = models.CharField(max_length=250, blank=True)
    #: BR-BIL-005: legacy appended an undefined `$collected_by` to the
    #: description, so the collector's identity was lost from every receipt.
    received_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="payments_received",
    )

    # ------------------------------------------------------------ multi-currency
    # `amount` above is always in the **base** currency — it is what allocations,
    # invoices and balances are denominated in. The three fields below record what
    # the payer actually handed over, when the money is not base currency.
    #
    # Pinning the rate row on the payment is the point. Legacy looked the rate up
    # again at *report* time, with no date filter, so a receipt printed in March
    # and the same receipt reprinted in June showed different amounts.
    tender_currency = models.ForeignKey(
        "schoolsettings.Currency",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="payments_tendered",
        help_text="Currency actually tendered. Null means the base currency.",
    )
    tender_amount = MoneyField(
        null=True,
        blank=True,
        help_text="Amount actually tendered, in `tender_currency`.",
    )
    exchange_rate = models.ForeignKey(
        "currency.ExchangeRate",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="payments",
        help_text="The exact rate row used. Pinned so the receipt never changes.",
    )

    class Meta:
        ordering = ("-received_on", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="payment_amount_positive"
            )
        ]
        indexes = [models.Index(fields=("learner", "received_on"))]

    def __str__(self):
        return f"{self.number} — {self.amount}"

    @property
    def allocated(self):
        return self.allocations.aggregate(total=models.Sum("amount"))["total"] or ZERO

    @property
    def unallocated(self):
        """Money received but not yet applied to an invoice — a credit on account."""
        return self.amount - self.allocated


class PaymentAllocation(AuditedModel):
    """
    Applies part or all of a payment to a specific invoice.

    This is the row that legacy simply did not have. Because payments lived
    inside a JSON blob, there was nothing to join an invoice to — which is why
    `student_fees_discounts.payment_id` was a varchar holding "{id}/{inv_no}".
    """

    payment = models.ForeignKey(
        Payment, on_delete=models.CASCADE, related_name="allocations"
    )
    invoice = models.ForeignKey(
        Invoice, on_delete=models.PROTECT, related_name="allocations"
    )
    amount = MoneyField(validators=[MinValueValidator(Decimal("0.0001"))])

    class Meta:
        ordering = ("payment", "invoice")
        constraints = [
            models.UniqueConstraint(
                fields=("payment", "invoice"), name="uniq_allocation_per_payment_invoice"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="allocation_amount_positive"
            ),
        ]

    def __str__(self):
        return f"{self.payment.number} → {self.invoice.number}: {self.amount}"
