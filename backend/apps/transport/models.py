"""
Transport — routes, the buses that serve them, and who rides.

★ **The transport roll is the hostel roll, copy-pasted — disabled guard and all.**

`admin/Route.php::studenttransportdetails()` still opens with:

    $data['title'] = 'Student Hostel Details';

It is `admin/Hostelroom.php::studenthosteldetails()` with the model swapped, and
it carried the broken parts across intact. Both it and `printTransportReport()`
have **no `hasPrivilege` call** — the only two methods in `admin/Route.php`
without one — and both contain the same commented-out narrowing, verbatim down
to the stray spacing on the closing brace:

    //    if(($userdata["role_id"] == 2) && ($userdata["class_teacher"] == "yes")){
    // $data["classlist"] =   $this->customlib->getClassbyteacher($userdata["id"]);
        if (!empty($data["classlist"])) { foreach (...) { $carray[] = $cvalue["id"]; } }
    //   }

And this one selects **more** than the hostel version:

    students.father_name, students.mother_name,
    students.father_phone, students.mother_phone, students.mobileno,
    vehicles.driver_name, vehicles.driver_contact

Every child on a bus, both parents' names and phone numbers, the child's own
mobile, and the driver's contact — behind no permission check at all.

★ **Money is a float in four places.** `transport_route.fare float(10,2)`, and
`student_transport_fees.amount`, `.amount_discount` and `.amount_fine` — all
`float(10,2)`, in a table whose entire purpose is money.

The rest:

* **Authorisation.** `admin/Vehroute.php` has **one check across four methods**
  — `edit($id)` and `delete($id)` have none. `user/Route.php` and
  `parent/Route.php` have **zero across three methods each**.
* **Allocation is a column on the learner.** `students.vehroute_id`, set to `0`
  when the form is blank — the same defect as `hostel_room_id`: one integer, no
  dates, no history, and a dangling `0` for everyone who does not ride.
* **A learner is pinned to a bus, not a route.** `vehroute_id` points at
  `vehicle_routes`, so moving a vehicle onto another route silently moves every
  learner assigned to it.
* `transport_route.no_of_vehicle int` is a **denormalised counter** written on
  create and edit, never reconciled against `vehicle_routes`, and read only in
  the `user/` and `parent/` views — the two controllers with no permission
  checks.
* `Route_model::getClass()` and `::getSection()` interpolate `$student_id` and
  `$class_id` straight into `$this->db->query()` with no binding. Neither has a
  caller anywhere in the application, so this is a **latent** injection sink
  rather than a reachable one — recorded because it is one caller away.
* `searchTransportDetails()` matches on `transport_route.route_title` and
  `vehicles.vehicle_no` — **name strings** — and applies the session filter only
  inside its three conditional branches, so a search with no criteria returns
  every session ever recorded.
* `studentTransportDetails()` dropped the `students.is_active = 'yes'` filter
  that the commented-out line above it still carries, so withdrawn learners
  appear on the roll.
* `is_active varchar(255) DEFAULT 'no'` on `transport_route` and
  `student_transport_fees`; **every route in the production data is `'no'`**.
* `student_transport_fees.date varchar(50)`; `updated_at varchar(50)` beside a
  real `created_at timestamp`.
* `vehicles` has **no `is_active` column at all**, and `vehicle_model` and
  `driver_licence` default to the *string* `'None'`.

Vehicles are not rebuilt here: module 12 already registered `fleet.Vehicle` with
a real driver, a real year and its own cost centre, so a bus's running costs and
its route are the same object.
"""

from django.core.validators import MinValueValidator
from django.db import models

from apps.core.fields import ZERO, MoneyField
from apps.core.models import AuditedModel, SoftDeleteModel


class Route(AuditedModel):
    """
    A journey the school runs.

    `no_of_vehicle` is gone: how many buses serve a route is counted from the
    assignments, so it cannot disagree with them.
    """

    code = models.CharField(max_length=32, unique=True, db_index=True)
    title = models.CharField(max_length=150)
    #: What a rider pays per term. Legacy's `fare float(10,2)`.
    fare = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    distance_km = models.PositiveIntegerField(default=0)
    note = models.CharField(max_length=400, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("code",)

    def __str__(self):
        return f"{self.code} {self.title}"


class VehicleAssignment(AuditedModel):
    """
    Which bus serves a route, and when.

    ★ Legacy's `vehicle_routes` had `route_id`, `vehicle_id` and a `created_at`
    — no end date, so a bus could never stop serving a route except by deleting
    the row, which erased that it ever had.

    The vehicle is `fleet.Vehicle` from module 12. Legacy's `vehicles` table was
    a second register with the driver as `varchar(50)`, the year as `varchar(4)`,
    no `is_active` at all, and defaults of the literal string `'None'`.
    """

    route = models.ForeignKey(
        Route, on_delete=models.PROTECT, related_name="vehicle_assignments"
    )
    vehicle = models.ForeignKey(
        "fleet.Vehicle", on_delete=models.PROTECT, related_name="route_assignments"
    )
    effective_from = models.DateField(db_index=True)
    effective_to = models.DateField(null=True, blank=True, db_index=True)
    note = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ("route__code", "-effective_from")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="assignment_end_not_before_start",
            )
        ]
        indexes = [models.Index(fields=("route", "effective_to"))]

    def __str__(self):
        return f"{self.vehicle_id} on {self.route_id}"

    @property
    def is_current(self):
        return self.effective_to is None


class TransportAllocation(SoftDeleteModel):
    """
    A learner riding a route, between two dates.

    ★ Legacy had `students.vehroute_id int(11)`, set to `0` when the form was
    blank: one integer on the learner, no dates, no history, and a dangling `0`
    for every learner who does not ride.

    It also pointed at `vehicle_routes` rather than the route, so moving a bus
    onto a different route silently moved every learner assigned to it. This
    points at the **route** — what the learner actually travels and pays for.
    """

    learner = models.ForeignKey(
        "learners.Learner",
        on_delete=models.PROTECT,
        related_name="transport_allocations",
    )
    route = models.ForeignKey(
        Route, on_delete=models.PROTECT, related_name="allocations"
    )
    academic_year = models.ForeignKey(
        "schoolsettings.AcademicYear",
        on_delete=models.PROTECT,
        related_name="transport_allocations",
    )
    #: Copied when the learner joins, so a later fare change cannot restate what
    #: they were charged — the same rule as a uniform sale line.
    fare = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    #: Where they get on. Legacy had nowhere to record this.
    pickup_point = models.CharField(max_length=150, blank=True)
    started_on = models.DateField(db_index=True)
    ended_on = models.DateField(null=True, blank=True, db_index=True)
    end_reason = models.CharField(max_length=250, blank=True)
    note = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ("-started_on", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ended_on__isnull=True)
                | models.Q(ended_on__gte=models.F("started_on")),
                name="transport_end_not_before_start",
            )
        ]
        indexes = [
            models.Index(fields=("route", "ended_on")),
            models.Index(fields=("learner", "ended_on")),
        ]

    def __str__(self):
        return f"{self.learner_id} on {self.route_id}"

    @property
    def is_current(self):
        """Still riding. Derived from the dates — there is no flag."""
        return self.ended_on is None


class TransportCharge(AuditedModel):
    """
    A term's transport fare, raised onto the learner's fee invoice.

    ★ Legacy kept `student_transport_fees` — a **parallel fee table** with
    `amount`, `amount_discount` and `amount_fine` all `float(10,2)` and `date` a
    `varchar(50)`, entirely separate from the fee ledger. A transport fee is a
    fee: this records that the fare was billed and points at the invoice line
    that carries it, so there is one receivable and one set of books.
    """

    allocation = models.ForeignKey(
        TransportAllocation, on_delete=models.PROTECT, related_name="charges"
    )
    term = models.ForeignKey(
        "schoolsettings.AcademicTerm",
        on_delete=models.PROTECT,
        related_name="transport_charges",
    )
    invoice_line = models.OneToOneField(
        "billing.InvoiceLine",
        on_delete=models.PROTECT,
        related_name="transport_charge",
    )
    amount = MoneyField(validators=[MinValueValidator(ZERO)])

    class Meta:
        ordering = ("-term__start_date", "-id")
        constraints = [
            # A learner is charged for a route once per term.
            models.UniqueConstraint(
                fields=("allocation", "term"), name="uniq_transport_charge_per_term"
            )
        ]

    def __str__(self):
        return f"{self.allocation_id} · {self.term_id}"
