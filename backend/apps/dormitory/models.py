"""
Dormitory — hostels, rooms and who sleeps in them.

★ **The boarder roll has no permission check, and its scoping is commented out.**

`admin/Hostelroom.php` has four `hasPrivilege` calls across eight methods. The
two without one are `studenthosteldetails()` and `printHostelReport()` — the
screens that list every boarder's **name, admission number, mobile number and
guardian's phone number**. In both, the class-teacher narrowing is commented
out:

    // if(($userdata["role_id"] == 2) && ($userdata["class_teacher"] == "yes")){
    // $data["classlist"] = $this->customlib->getClassbyteacher($userdata["id"]);
    ...
    // }

…while `$carray` is still built from `$this->class_model->get()` — *every* class
— and handed to `studentHostelDetails($carray)`. So the guard that would narrow
the roll is disabled, and the method that would refuse the request does not
exist.

★ **The module is duplicated four ways, with authorisation removed from three.**

| Controller | Base class | `hasPrivilege` | Methods |
|---|---|---|---|
| `admin/Hostel` | `Admin_Controller` | 4 | 5 |
| `admin/Hostelroom` | `Admin_Controller` | 4 | 8 |
| `admin/Roomtype` | `Admin_Controller` | 4 | 5 |
| `user/Hostel` | **`CI_Controller`** | **0** | 5 |
| `user/Hostelroom` | `Student_Controller` | **0** | 5 |
| `parent/Hostel` | `Parent_Controller` | **0** | 5 |
| `parent/Hostelroom` | `Parent_Controller` | **0** | 2 |

**17 of 35 methods have no permission check.** `user/Hostel.php` extends bare
`CI_Controller` rather than a session-checked base, so it requires **no login at
all** — and it exposes `create()`, `edit()` and `delete()`. It still redirects to
`admin/hostel/index`, still loads `admin/hostel/createhostel`, and still carries
`$data['title'] = 'Add Library';` from whatever it was copied from: these are
the admin controller with the four guards deleted.

The rest:

* **Allocation is a column on the learner.** `students.hostel_room_id int(11)
  NOT NULL` — one integer, no dates, no history. Nothing can say who was in a
  room last term, and `NOT NULL` with no default means a day scholar carries
  `0`, pointing at a room that does not exist.
* **Capacity is captured and never read.** `hostel.intake` and
  `hostel_rooms.no_of_bed` are validated as required on four controllers and
  consulted by **none** — nothing stops a fifth learner going into a four-bed
  room.
* **`hostel_rooms.cost_per_bed float(10,2)`** — money as a float, written by
  four controllers and read by **none**. Boarding was never billed from it.
* **A hostel is Girls, Boys or Combine** — a hardcoded PHP array in
  `Customlib::getHostaltype()` stored as `varchar(50)` — and **nothing checks
  that a girl is allocated to a girls' hostel**.
* `hostel.is_active varchar(255) DEFAULT 'no'`: a boolean as text, never set by
  `create()` and never read by anything, so every hostel is born inactive and it
  makes no difference.
* `updated_at varchar(50)` beside a real `created_at timestamp`.
* `Hostel_model::addhostel()` is one function doing insert-or-update on the
  presence of `id`, so a forged `id` in a create post silently overwrites another
  hostel — and `Hostel_model::get_hostel($id)` queries **`hostel_rooms`**.
* `Hostelroom_model::searchHostelDetails()` matches on `hostel.hostel_name`, a
  name string, and `studentHostelDetails()` carries the hardcoded `role_id == 2`
  class-teacher test (BR-ACAD-009).
"""

from django.core.validators import MinValueValidator
from django.db import models

from apps.core.fields import ZERO, MoneyField
from apps.core.models import AuditedModel, SoftDeleteModel


class HostelType(models.TextChoices):
    """
    Who a hostel takes.

    Legacy's `Customlib::getHostaltype()` was a hardcoded PHP array —
    `Girls`/`Boys`/`Combine` — stored into a `varchar(50)`, and nothing ever
    checked an allocation against it.
    """

    BOYS = "boys", "Boys"
    GIRLS = "girls", "Girls"
    MIXED = "mixed", "Mixed"


class Hostel(AuditedModel):
    """A boarding house."""

    code = models.CharField(max_length=32, unique=True, db_index=True)
    name = models.CharField(max_length=150)
    hostel_type = models.CharField(
        max_length=8, choices=HostelType.choices, default=HostelType.MIXED
    )
    address = models.CharField(max_length=400, blank=True)
    warden = models.ForeignKey(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="hostels_warded",
    )
    #: What the house can hold, independent of how the rooms are laid out.
    #: Legacy's `intake` was captured on four controllers and read by none.
    intake = models.PositiveIntegerField(default=0)
    description = models.CharField(max_length=400, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("code",)

    def __str__(self):
        return f"{self.code} {self.name}"


class RoomType(AuditedModel):
    """Single, double, dormitory — how a room is laid out."""

    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=250, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class Room(AuditedModel):
    """
    A room in a hostel.

    `bed_count` is a real limit here. Legacy validated `no_of_bed` as required on
    four controllers and then never consulted it, so a fifth learner could be
    put in a four-bed room.
    """

    hostel = models.ForeignKey(Hostel, on_delete=models.PROTECT, related_name="rooms")
    room_type = models.ForeignKey(
        RoomType, on_delete=models.PROTECT, related_name="rooms"
    )
    room_no = models.CharField(max_length=32)
    bed_count = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    #: What a bed costs for a term. Legacy's `cost_per_bed float(10,2)` was
    #: money as a float, written by four controllers and read by none.
    boarding_fee = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    description = models.CharField(max_length=250, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("hostel__code", "room_no")
        constraints = [
            models.UniqueConstraint(
                fields=("hostel", "room_no"), name="uniq_room_no_per_hostel"
            ),
            models.CheckConstraint(
                condition=models.Q(bed_count__gt=0), name="room_has_at_least_one_bed"
            ),
        ]

    def __str__(self):
        return f"{self.hostel.code} {self.room_no}"

    @property
    def label(self):
        return f"{self.hostel.name} · Room {self.room_no}"


class RoomAllocation(SoftDeleteModel):
    """
    A learner in a bed, between two dates.

    ★ Legacy had no such record: a learner's room was
    `students.hostel_room_id int(11) NOT NULL`, a single integer on the learner.
    Moving rooms overwrote it, so nothing could say who was in a room last term,
    and `NOT NULL` with no default meant every day scholar carried `0` —
    a reference to a room that does not exist.

    `vacated_on` is its own field. There is no flag to invert.
    """

    learner = models.ForeignKey(
        "learners.Learner", on_delete=models.PROTECT, related_name="room_allocations"
    )
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="allocations")
    academic_year = models.ForeignKey(
        "schoolsettings.AcademicYear",
        on_delete=models.PROTECT,
        related_name="room_allocations",
    )
    allocated_on = models.DateField(db_index=True)
    vacated_on = models.DateField(null=True, blank=True, db_index=True)
    #: Why they left — transferred, term ended, withdrawn.
    vacate_reason = models.CharField(max_length=250, blank=True)
    note = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ("-allocated_on", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(vacated_on__isnull=True)
                | models.Q(vacated_on__gte=models.F("allocated_on")),
                name="vacated_not_before_allocated",
            )
        ]
        indexes = [
            models.Index(fields=("room", "vacated_on")),
            models.Index(fields=("learner", "vacated_on")),
        ]

    def __str__(self):
        return f"{self.learner_id} in {self.room_id}"

    @property
    def is_current(self):
        """Still in the bed. Derived, never stored."""
        return self.vacated_on is None
