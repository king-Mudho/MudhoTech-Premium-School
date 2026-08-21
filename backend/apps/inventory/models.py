"""
Inventory — items, stores, stock movements and issues.

★ **`is_returned` means the opposite of its name, at both ends.**

`item_issue.is_returned int(2) NOT NULL DEFAULT '1'`, and `Issueitem::add()`
never sets it — so **every item issued is born flagged as returned**. Then
`Issueitem::returnItem()` does:

    $data = array('id' => $issue_id, 'is_returned' => 0, 'return_date' => date('Y-m-d'));

…so **returning an item marks it as not returned**. The flag is inverted in both
directions, which means nothing in the system can say what is actually out.

The rest:

* `returnItem()` also overwrites `return_date` — which held the **due date** from
  the issue form. Same defect as the library: one column, two meanings, the
  first destroyed by the second.
* **`Issueitem` has one permission check across seven methods.** `create()`,
  `add()`, `delete()`, `getUser()` and `returnItem()` have none at all — anyone
  authenticated can issue or return stock.
* **`item_stock.symbol varchar(10) DEFAULT '+'`** — the *direction* of a stock
  movement is a plus or minus sign stored as text. Stock on hand depends on
  parsing that character, and a typo silently reverses a movement.
* `item_issue.issue_to`, `.issue_from`, `.received_by`, `.issue_by` are all
  `varchar(100)` name strings.
* **There is no cost anywhere on `item_stock`** — inventory has no valuation.
* `item_category.is_active varchar(255)`, `item_stock.is_active varchar(10)`,
  `item_issue.is_active varchar(10)` — booleans as text; `updated_at varchar(50)`
  beside a real `created_at timestamp`.
* `item_supplier` is a **third** supplier table, after `supplier` and the uniform
  supplier. Module 11 built one party register; this module reuses it.
"""

from django.core.validators import MinValueValidator
from django.db import models

from apps.core.fields import ZERO, MoneyField
from apps.core.models import AuditedModel, SoftDeleteModel


class ItemCategory(AuditedModel):
    """A grouping of items. Legacy's `item_category.is_active` was varchar(255)."""

    name = models.CharField(max_length=150, unique=True)
    description = models.CharField(max_length=250, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)
        verbose_name_plural = "item categories"

    def __str__(self):
        return self.name


class Store(AuditedModel):
    """A place stock is held."""

    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=150)
    description = models.CharField(max_length=250, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("code",)

    def __str__(self):
        return f"{self.code} {self.name}"


class Item(SoftDeleteModel):
    """
    Something the school keeps stock of.

    Soft-deleted: an item carries movement history, and deleting it would leave
    the stock ledger referring to nothing.
    """

    code = models.CharField(max_length=32, unique=True, db_index=True)
    name = models.CharField(max_length=200)
    category = models.ForeignKey(
        ItemCategory, on_delete=models.PROTECT, related_name="items"
    )
    unit = models.CharField(max_length=20, default="each")
    #: What one unit is worth, for the valuation legacy could not produce.
    unit_cost = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    #: Below this, the item appears on the reorder report. Legacy had no such
    #: notion, so running out was only ever discovered at the shelf.
    reorder_level = models.PositiveIntegerField(default=0)
    description = models.CharField(max_length=400, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("code",)
        indexes = [models.Index(fields=("category", "is_active"))]

    def __str__(self):
        return f"{self.code} {self.name}"


class MovementKind(models.TextChoices):
    """
    What happened to the stock.

    ★ This replaces `item_stock.symbol varchar(10) DEFAULT '+'`. The direction is
    a property of the kind — a receipt always adds, an issue always removes — so
    it cannot be mistyped, and a movement's meaning is legible without parsing a
    character.
    """

    RECEIPT = "receipt", "Received"
    ISSUE = "issue", "Issued out"
    RETURN = "return", "Returned to store"
    ADJUSTMENT_IN = "adjustment_in", "Adjustment — increase"
    ADJUSTMENT_OUT = "adjustment_out", "Adjustment — decrease"
    TRANSFER_IN = "transfer_in", "Transferred in"
    TRANSFER_OUT = "transfer_out", "Transferred out"
    WRITE_OFF = "write_off", "Written off"


#: Which kinds add to stock and which remove from it.
INBOUND_KINDS = (
    MovementKind.RECEIPT,
    MovementKind.RETURN,
    MovementKind.ADJUSTMENT_IN,
    MovementKind.TRANSFER_IN,
)
OUTBOUND_KINDS = (
    MovementKind.ISSUE,
    MovementKind.ADJUSTMENT_OUT,
    MovementKind.TRANSFER_OUT,
    MovementKind.WRITE_OFF,
)


class StockMovement(AuditedModel):
    """
    One change to the stock of one item in one store.

    `quantity` is always positive; the direction comes from `kind`. Legacy stored
    a signed `symbol` character alongside a positive quantity, so the sign and
    the meaning could disagree and a typo reversed a movement silently.
    """

    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="movements")
    store = models.ForeignKey(Store, on_delete=models.PROTECT, related_name="movements")
    kind = models.CharField(max_length=20, choices=MovementKind.choices)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    moved_on = models.DateField(db_index=True)
    #: Where it came from, when it was bought. Reuses the one party register
    #: built in module 11 rather than legacy's third supplier table.
    supplier = models.ForeignKey(
        "partners.Partner",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="stock_movements",
        limit_choices_to={"is_supplier": True},
    )
    #: What this movement was worth. Legacy had no cost on a movement at all.
    unit_cost = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    reference = models.CharField(max_length=100, blank=True)
    note = models.CharField(max_length=400, blank=True)
    #: Set when the movement came from issuing something out, so the two cannot
    #: drift apart.
    issue = models.ForeignKey(
        "inventory.ItemIssue",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="movements",
    )

    class Meta:
        ordering = ("-moved_on", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="movement_quantity_positive"
            )
        ]
        indexes = [
            models.Index(fields=("item", "store", "moved_on")),
            models.Index(fields=("kind",)),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} {self.quantity}"

    @property
    def signed_quantity(self):
        """Positive adds to stock, negative removes."""
        return self.quantity if self.kind in INBOUND_KINDS else -self.quantity

    @property
    def value(self):
        return self.unit_cost * self.quantity


class ItemIssue(AuditedModel):
    """
    Stock handed to a person, and whether it came back.

    ★ There is no `is_returned` flag. `returned_quantity < quantity` *is* the
    definition of "still out" — legacy's flag defaulted to 1 (returned) and was
    set to 0 (not returned) by the return action, so it meant the opposite of its
    name in both directions and nothing could say what was actually issued.

    `due_on` and `returned_on` are separate fields, for the same reason as the
    library: legacy overwrote the due date with the return date.
    """

    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="issues")
    store = models.ForeignKey(Store, on_delete=models.PROTECT, related_name="issues")
    #: The person holding it — a real key, not `issue_to varchar(100)`.
    issued_to = models.ForeignKey(
        "staff.StaffProfile", on_delete=models.PROTECT, related_name="item_issues"
    )
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    issued_on = models.DateField(db_index=True)
    #: When it is expected back. Null means consumable, not expected back.
    due_on = models.DateField(null=True, blank=True)
    returned_on = models.DateField(null=True, blank=True, db_index=True)
    returned_quantity = models.PositiveIntegerField(default=0)
    note = models.CharField(max_length=400, blank=True)

    issued_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="item_issues_made",
    )
    received_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="item_issues_received",
    )

    class Meta:
        ordering = ("-issued_on", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="issue_quantity_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(returned_quantity__lte=models.F("quantity")),
                name="cannot_return_more_than_issued",
            ),
            models.CheckConstraint(
                condition=models.Q(due_on__isnull=True)
                | models.Q(due_on__gte=models.F("issued_on")),
                name="issue_due_on_or_after_issue",
            ),
        ]
        indexes = [models.Index(fields=("issued_to", "returned_on"))]

    def __str__(self):
        return f"{self.quantity} x item {self.item_id}"

    @property
    def is_outstanding(self):
        return self.returned_quantity < self.quantity

    @property
    def quantity_outstanding(self):
        return self.quantity - self.returned_quantity

    def days_overdue(self, as_of=None):
        from django.utils import timezone

        if self.due_on is None or not self.is_outstanding:
            return 0
        reference = as_of or timezone.localdate()
        return max((reference - self.due_on).days, 0)
