"""
The vehicle fleet, and expenditure attributed to it.

**Blueprint correction — module 12 is not a module.**

The Blueprint lists "MV Expenses" as roadmap module 12 with its own permission
code under Customers & Suppliers, and notes it should be confirmed before
building. Having read it: there is **no `mv_expenses` table**. What exists is a
`varchar(100)` column called `mv_expense` on `cashbook` and `supplier_invoice`
holding a vehicle number, plus two report screens (`MV_expenses.php`) that read
it. It is a report over a tag, not a module.

Three defects in those two screens:

* **The "All" branch drops the filter entirely.** Both
  `mv_expense_history_TO_FROM()` and `mv_expense_report_TO_FROM()` select from
  `cashbook` with only a date range — no `mv_expense` condition at all. Choosing
  "All vehicles" therefore reports **the entire cash book** as motor-vehicle
  expense.
* **A cross-wired parameter.** `mv_expense_report()` calls
  `mv_expense_report_search($gl_account, $from, $to)`, and the model filters
  `WHERE mv_expense = $gl_account`. The GL-account filter is applied to the
  *vehicle* column, so it matches nothing unless an account name happens to
  equal a vehicle number.
* **Dates compared as strings.** `cashbook.date` is `varchar(20)` and the query
  does `WHERE date >= '...'` — a lexical comparison, wrong for any format that
  is not ISO, and legacy writes several.

So rather than a fourth bespoke table, the attribution became a **ledger
dimension** — `finance.CostCentre` on `JournalLine`. A vehicle is one kind of
cost centre; a department or project is another. "MV expenses" is then the
general cost-centre report filtered to vehicles, and the next request to analyse
spend by something else needs no new module at all.
"""

from django.db import models

from apps.core.models import AuditedModel, SoftDeleteModel


class VehicleStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    OFF_ROAD = "off_road", "Off road"
    DISPOSED = "disposed", "Disposed"


class Vehicle(SoftDeleteModel):
    """
    One vehicle in the school's fleet.

    Legacy's `vehicles` table exists and is real, but nothing referenced it by
    key: the cash book carried the **vehicle number as a string**, so renumbering
    a vehicle detached its entire expense history.

    Each vehicle owns a `CostCentre`, created with it. That is what makes
    expenditure attributable, and it is why the expense report is a ledger query
    rather than a bespoke one.
    """

    registration = models.CharField(max_length=20, unique=True, db_index=True)
    make = models.CharField(max_length=100, blank=True)
    model = models.CharField(max_length=100, blank=True)
    #: A real integer year. Legacy had `manufacture_year varchar(4)`.
    manufacture_year = models.PositiveSmallIntegerField(null=True, blank=True)
    #: The driver as a real person, not `driver_name varchar(50)`.
    driver = models.ForeignKey(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="vehicles_driven",
    )
    #: Set when the vehicle is also on the fixed-asset register, so its running
    #: costs and its depreciation can be seen together.
    asset = models.OneToOneField(
        "fixedassets.Asset",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="vehicle",
    )
    cost_centre = models.OneToOneField(
        "finance.CostCentre",
        on_delete=models.PROTECT,
        related_name="vehicle",
    )
    capacity = models.PositiveSmallIntegerField(null=True, blank=True)
    status = models.CharField(
        max_length=16, choices=VehicleStatus.choices, default=VehicleStatus.ACTIVE
    )
    note = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ("registration",)
        indexes = [models.Index(fields=("status",))]

    def __str__(self):
        return self.registration


class OdometerReading(AuditedModel):
    """
    A mileage reading, so cost per kilometre is answerable.

    Not in legacy at all — which is why "MV expenses" could report what a
    vehicle cost but never whether that was reasonable for the distance it
    covered.
    """

    vehicle = models.ForeignKey(
        Vehicle, on_delete=models.CASCADE, related_name="readings"
    )
    read_on = models.DateField(db_index=True)
    kilometres = models.PositiveIntegerField()
    note = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ("vehicle", "-read_on")
        constraints = [
            models.UniqueConstraint(
                fields=("vehicle", "read_on"), name="uniq_reading_per_vehicle_day"
            )
        ]

    def __str__(self):
        return f"{self.vehicle_id} @ {self.kilometres}km on {self.read_on}"
