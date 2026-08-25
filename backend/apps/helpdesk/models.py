"""
Help Desk / Front Office — enquiries, visitors, calls, post and complaints.

★ **The file downloads have no permission check, and build a path from the URL.**

Front Office is otherwise the **best-guarded area of the legacy codebase**: 40
`hasPrivilege` calls across 59 methods, all eight of its own codes, and every
code exists in the database. The gap is specific and it is the file handling:

    public function download($documents) {
        $this->load->helper('download');
        $filepath = "./uploads/front_office/dispatch_receive/" . $documents;
        $data = file_get_contents($filepath);
        force_download($documents, $data);
    }

No permission check, and the filename is concatenated into a path with no
sanitisation. The same method appears in `Dispatch.php`, `Visitors.php` and
`Complaint.php`. `Dispatch::imagedelete($id, $image)` is unguarded too — it
deletes an attachment.

`permitted_uri_chars` (`a-z 0-9~%.:_\\-@\\=`) blocks a literal `/` in a URI
segment, which stops the simplest traversal; whether an encoded separator
survives the web server and CodeIgniter's decoding is server-dependent and has
not been tested here. The **missing authorisation is unambiguous either way**:
any authenticated admin-area user can fetch or delete any front-office
attachment.

★ **None of the five registers has a status, an owner, or a timestamp.**

`enquiry`, `visitors_book`, `general_calls`, `dispatch_receive` and `complaint`
all record an intake and stop. `assigned` is a `varchar` name string in two of
them; `complaint` — the register that most needs a resolution state — has none
at all, only a single `action_taken varchar(200)` that each edit overwrites.
There is no notion of a ticket, an owner, a state or a due date anywhere.

The rest:

* `visitors_book.in_time varchar(20)` and `.out_time varchar(20)` — **times as
  text**, so nothing can compute how long a visitor stayed, sort by arrival, or
  answer "who is still in the building?"
* **`visitors_book.no_of_pepple`** — "people" misspelled, frozen into the schema.
* **`general_calls.call_dureation varchar(50)`** — "duration" misspelled, *and* a
  duration stored as text.
* `dispatch_receive.date varchar(20)` — the dispatch date as text, sitting
  beside a real `created_at timestamp`; `updated_at varchar(255)`.
* `complaint.complaint_type varchar(15)` — **fifteen characters** for a type
  name, held as a string although `complaint_type` is a table. Anything longer
  truncates. `complaint.source varchar(15)` likewise.
* `enquiry.reference varchar(20)` and `visitors_book.purpose varchar(20)` are
  strings although `reference` and `visitors_purpose` are both tables.
* `enquiry.class int(11)` — a bare integer with no foreign key.
* `enquiry.follow_up_date date NOT NULL` and `general_calls.follow_up_date date
  NOT NULL` — no default, so an enquiry needing no follow-up stores
  `0000-00-00`.
* `contact varchar(12)` on visitors and calls — an international number with a
  country code and spaces does not fit.
* The permission code is spelled **`setup_font_office`** — "font", not "front".
  It is misspelled identically in the database, so the checks do work; it is a
  wart, not a defect.
"""

from django.db import models

from apps.core.models import AuditedModel, SoftDeleteModel


# --------------------------------------------------------------- the lookups


class EnquirySource(models.TextChoices):
    """Legacy's `enquiry.source varchar(50)` — free text."""

    WALK_IN = "walk_in", "Walk-in"
    PHONE = "phone", "Telephone"
    EMAIL = "email", "Email"
    WEBSITE = "website", "Website"
    REFERRAL = "referral", "Referral"
    OTHER = "other", "Other"


class ReferenceSource(AuditedModel):
    """
    How someone heard about the school. Legacy's `reference` table — which
    `enquiry.reference varchar(20)` pointed at by name rather than by key.
    """

    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=250, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class VisitPurpose(AuditedModel):
    """Legacy's `visitors_purpose`, reached by `purpose varchar(20)`."""

    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=250, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class ComplaintType(AuditedModel):
    """
    Legacy's `complaint_type`, reached by `complaint.complaint_type varchar(15)`
    — fifteen characters, so a longer type name truncated on the way in.
    """

    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=250, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


# ------------------------------------------------------------- shared states


class TicketStatus(models.TextChoices):
    """
    ★ The state legacy had nowhere to put.

    `enquiry.status` was `varchar(100)` free text; `complaint` had no status
    column at all, so nothing could say whether a complaint had been dealt with.
    """

    OPEN = "open", "Open"
    IN_PROGRESS = "in_progress", "Being dealt with"
    RESOLVED = "resolved", "Resolved"
    CLOSED = "closed", "Closed"


OPEN_STATUSES = (TicketStatus.OPEN, TicketStatus.IN_PROGRESS)


# ------------------------------------------------------------------ registers


class Enquiry(SoftDeleteModel):
    """
    Somebody asking about a place at the school.

    Legacy's `enquiry`: `reference` and `assigned` as strings, `class` a bare
    int, `status varchar(100)` free text, `follow_up_date date NOT NULL` with no
    default, and no timestamps of any kind.
    """

    reference = models.CharField(max_length=32, unique=True, db_index=True)
    name = models.CharField(max_length=150)
    contact = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=400, blank=True)

    source = models.CharField(
        max_length=16, choices=EnquirySource.choices, default=EnquirySource.WALK_IN
    )
    #: A key, not `enquiry.reference varchar(20)`.
    reference_source = models.ForeignKey(
        ReferenceSource,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="enquiries",
    )
    #: The class-section they are asking about. Legacy had `class int(11)`.
    class_level = models.ForeignKey(
        "academics.ClassLevel",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="enquiries",
    )
    number_of_children = models.PositiveSmallIntegerField(default=1)

    enquired_on = models.DateField(db_index=True)
    description = models.TextField(blank=True)

    #: A real person. Legacy had `assigned varchar(100)`.
    assigned_to = models.ForeignKey(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="enquiries_assigned",
    )
    status = models.CharField(
        max_length=16, choices=TicketStatus.choices, default=TicketStatus.OPEN
    )
    #: Nullable. Legacy's was `NOT NULL` with no default, so an enquiry needing
    #: no follow-up stored `0000-00-00`.
    follow_up_on = models.DateField(null=True, blank=True, db_index=True)
    outcome = models.CharField(max_length=400, blank=True)
    closed_on = models.DateField(null=True, blank=True)
    #: Set if the enquiry became an admission.
    admitted_learner = models.ForeignKey(
        "learners.Learner",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="from_enquiry",
    )

    class Meta:
        ordering = ("-enquired_on", "-id")
        verbose_name_plural = "enquiries"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(closed_on__isnull=True)
                | models.Q(closed_on__gte=models.F("enquired_on")),
                name="enquiry_closed_not_before_raised",
            )
        ]
        indexes = [models.Index(fields=("status", "follow_up_on"))]

    def __str__(self):
        return f"{self.reference} — {self.name}"

    @property
    def is_open(self):
        return self.status in OPEN_STATUSES


class VisitorLog(AuditedModel):
    """
    Who came to the school, and whether they have left.

    ★ Legacy's `visitors_book` stored `in_time` and `out_time` as
    `varchar(20)`, so nothing could compute a stay, sort by arrival, or answer
    "who is still in the building?" — the one question a visitor book exists to
    answer. It also had `no_of_pepple`.
    """

    name = models.CharField(max_length=150)
    contact = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    #: A key, not `purpose varchar(20)`.
    purpose = models.ForeignKey(
        VisitPurpose, on_delete=models.PROTECT, related_name="visits"
    )
    #: Who or what they came to see.
    visiting = models.CharField(max_length=150, blank=True)
    id_proof = models.CharField(max_length=100, blank=True)
    #: Spelled correctly, and a real number.
    number_of_people = models.PositiveSmallIntegerField(default=1)

    #: Real timestamps. This is what makes "still on site" answerable.
    signed_in_at = models.DateTimeField(db_index=True)
    signed_out_at = models.DateTimeField(null=True, blank=True, db_index=True)
    note = models.CharField(max_length=400, blank=True)

    class Meta:
        ordering = ("-signed_in_at",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(signed_out_at__isnull=True)
                | models.Q(signed_out_at__gte=models.F("signed_in_at")),
                name="signed_out_not_before_in",
            )
        ]

    def __str__(self):
        return f"{self.name} @ {self.signed_in_at}"

    @property
    def is_on_site(self):
        """Derived from the timestamps — there is no flag."""
        return self.signed_out_at is None

    @property
    def minutes_on_site(self):
        if self.signed_out_at is None:
            return None
        return int((self.signed_out_at - self.signed_in_at).total_seconds() // 60)


class CallDirection(models.TextChoices):
    """Legacy's `call_type varchar(20)` — free text."""

    INCOMING = "incoming", "Incoming"
    OUTGOING = "outgoing", "Outgoing"


class PhoneCall(AuditedModel):
    """
    A call the front office took or made.

    Legacy's `general_calls`, with **`call_dureation varchar(50)`** — misspelled
    and stored as text, so call time could not be totalled or averaged.
    """

    name = models.CharField(max_length=150)
    contact = models.CharField(max_length=30, blank=True)
    direction = models.CharField(
        max_length=10, choices=CallDirection.choices, default=CallDirection.INCOMING
    )
    called_on = models.DateField(db_index=True)
    #: Spelled correctly, and a real number of minutes.
    duration_minutes = models.PositiveSmallIntegerField(default=0)
    description = models.TextField(blank=True)
    follow_up_on = models.DateField(null=True, blank=True, db_index=True)
    note = models.CharField(max_length=400, blank=True)
    assigned_to = models.ForeignKey(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="calls_assigned",
    )

    class Meta:
        ordering = ("-called_on", "-id")

    def __str__(self):
        return f"{self.name} ({self.get_direction_display()})"


class PostalDirection(models.TextChoices):
    """Legacy's `dispatch_receive.type varchar(10)` — an untyped string."""

    DISPATCH = "dispatch", "Dispatched"
    RECEIVE = "receive", "Received"


class PostalItem(AuditedModel):
    """
    Post sent or received.

    Legacy's `dispatch_receive`, with `date varchar(20)` — the dispatch date as
    **text**, sitting beside a real `created_at timestamp` — and
    `updated_at varchar(255)`.
    """

    reference_no = models.CharField(max_length=64, blank=True, db_index=True)
    direction = models.CharField(max_length=10, choices=PostalDirection.choices)
    from_title = models.CharField(max_length=200, blank=True)
    to_title = models.CharField(max_length=200, blank=True)
    address = models.CharField(max_length=400, blank=True)
    #: A real date. Legacy's was a varchar(20).
    posted_on = models.DateField(db_index=True)
    note = models.CharField(max_length=400, blank=True)
    attachment = models.FileField(
        upload_to="helpdesk/postal/", null=True, blank=True
    )

    class Meta:
        ordering = ("-posted_on", "-id")
        indexes = [models.Index(fields=("direction", "posted_on"))]

    def __str__(self):
        return f"{self.get_direction_display()} {self.reference_no}".strip()


class Complaint(SoftDeleteModel):
    """
    A complaint, and what was done about it.

    ★ Legacy's `complaint` had **no status column at all**, so nothing could say
    whether a complaint had been dealt with — only a single
    `action_taken varchar(200)` that each edit overwrote. `complaint_type` and
    `source` were `varchar(15)`, so a longer name truncated on the way in.
    """

    reference = models.CharField(max_length=32, unique=True, db_index=True)
    complaint_type = models.ForeignKey(
        ComplaintType, on_delete=models.PROTECT, related_name="complaints"
    )
    source = models.CharField(
        max_length=16, choices=EnquirySource.choices, default=EnquirySource.WALK_IN
    )
    name = models.CharField(max_length=150)
    contact = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    #: Set when the complainant is a known learner's family.
    learner = models.ForeignKey(
        "learners.Learner",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="complaints",
    )

    received_on = models.DateField(db_index=True)
    description = models.TextField()

    assigned_to = models.ForeignKey(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="complaints_assigned",
    )
    status = models.CharField(
        max_length=16, choices=TicketStatus.choices, default=TicketStatus.OPEN
    )
    #: When it should be answered by. Legacy had no notion of a due date.
    due_on = models.DateField(null=True, blank=True, db_index=True)
    resolution = models.CharField(max_length=400, blank=True)
    resolved_on = models.DateField(null=True, blank=True)
    attachment = models.FileField(
        upload_to="helpdesk/complaints/", null=True, blank=True
    )

    class Meta:
        ordering = ("-received_on", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(resolved_on__isnull=True)
                | models.Q(resolved_on__gte=models.F("received_on")),
                name="complaint_resolved_not_before_received",
            ),
            # A resolved complaint says how it was resolved.
            models.CheckConstraint(
                condition=~models.Q(status=TicketStatus.RESOLVED)
                | models.Q(resolved_on__isnull=False),
                name="resolved_complaint_has_a_date",
            ),
        ]
        indexes = [models.Index(fields=("status", "due_on"))]

    def __str__(self):
        return f"{self.reference} — {self.name}"

    @property
    def is_open(self):
        return self.status in OPEN_STATUSES

    @property
    def is_overdue(self):
        """Derived. Legacy had no due date to be late against."""
        from django.utils import timezone

        return (
            self.is_open
            and self.due_on is not None
            and self.due_on < timezone.localdate()
        )


class ActivityNote(AuditedModel):
    """
    A note against an enquiry or a complaint.

    ★ Legacy overwrote `action_taken` on each edit, so only the most recent
    handling survived — the same defect shape as Discipline's incident record.
    """

    enquiry = models.ForeignKey(
        Enquiry,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="notes",
    )
    complaint = models.ForeignKey(
        Complaint,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="notes",
    )
    noted_on = models.DateField(db_index=True)
    note = models.TextField()
    noted_by = models.ForeignKey(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="helpdesk_notes",
    )

    class Meta:
        ordering = ("noted_on", "id")
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(enquiry__isnull=False, complaint__isnull=True)
                    | models.Q(enquiry__isnull=True, complaint__isnull=False)
                ),
                name="note_belongs_to_one_thing",
            )
        ]

    def __str__(self):
        return f"{self.noted_on}: {self.note[:40]}"
