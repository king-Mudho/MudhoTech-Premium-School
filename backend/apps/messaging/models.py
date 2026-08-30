"""
Messages — the notice board, and sending mail/SMS to the school.

Legacy split this across two unrelated halves and got both wrong in the same
way: the gate was on the screen, not on the act.

★ **The three methods that actually send mail and SMS have no permission check
at all.** `admin/Mailsms.php` carries **1 check across 9 methods**, and that one
check is on `compose()` — the method that *renders the form*. `send_individual()`,
`send_group()` and `send_class()` — the methods that email and text every
learner, guardian and staff member in the school — are unguarded. SMS costs
money per message.

★ **`Mailsms::edit()` and `::delete()` are the vehicle controller, copy-pasted.**

    public function edit($id) {
        $data['title'] = 'Add Vehicle';
        $editvehicle   = $this->vehicle_model->get($id);
        ...
        $this->vehicle_model->add($data);
    }

    public function delete($id) {
        $data['title'] = 'Fees Master List';
        $this->vehicle_model->remove($id);
    }

`admin/mailsms/delete/{id}` **destroys a vehicle from the fleet**, and neither
method is guarded. The titles record the copy-paste twice over: one says
"Add Vehicle", the other "Fees Master List".

★ **`send_group()` never records who it sent to** — `'group_list' => json_encode(array())`,
a hardcoded empty array. A school could blast every parent it has and keep no
record of the fact.

★ **The visibility columns are `varchar(10)` compared case-inconsistently.**
`send_notification.visible_student/_staff/_parent varchar(10) DEFAULT 'no'`; the
controller writes `'Yes'`/`'No'`; `getNotificationForStudent` compares `='Yes'`
while `getUnreadStaffNotification` compares `='yes'` — **in the same model
file**. Both work only because MySQL's default collation is case-insensitive.
This is the module-24 defect again, and here the codebase disagrees with itself
about the spelling.

★ **`updateStatusforStaff()` looks up the wrong column.**

    public function updateStatusforStaff($notification_id, $staff_id) {
        $this->db->where('notification_id', $notification_id);
        $this->db->where('parent_id', $staff_id);      // parent_id
        ...
        $data = array('notification_id' => ..., 'staff_id' => $staff_id);   // staff_id

It queries `parent_id` and inserts `staff_id`, so the "already read?" test never
matches a staff read: every click inserts another row. It is
`updateStatusforParent` copy-pasted with only the insert changed.

★ **The publish date is collected, validated, stored and never read.** All four
reader queries open with `$date = date('Y-m-d');` and **never use `$date`**. A
notice scheduled for next term is visible the moment it is saved. Beside it,
`send_notification.is_active varchar(255) DEFAULT 'no'` is written on insert and
read by no query in the codebase — the same dead column as module 24's
`contents.is_active`.

Business rules:

BR-MSG-001  Sending is an action, and the permission is checked on the act.
BR-MSG-002  Every recipient of a campaign is recorded, with what happened.
BR-MSG-003  A person is resolved once. The same address is never sent twice in
            one campaign.
BR-MSG-004  Audience is a set of typed segments, not three `varchar(10)` flags.
BR-MSG-005  A notice is visible only inside its publish window.
BR-MSG-006  A read is recorded once per person per notice.
BR-MSG-007  Sending happens on a worker, not in the request, and a campaign
            reports what actually happened rather than always "sent
            successfully".
BR-MSG-008  Channel credentials live in the environment, never in the database
            and never in an API response.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import AuditedModel, TimeStampedModel


class AudienceKind(models.TextChoices):
    """
    Who a message is for.

    ★ BR-MSG-004. Legacy had three `varchar(10)` columns holding `'Yes'`/`'No'`
    — `visible_student`, `visible_staff`, `visible_parent` — plus a
    `notification_roles` join used only for staff. It could not express "Grade 4
    only", or "the guardians of Grade 4", which is most of what a school
    actually wants to say.
    """

    ALL_STAFF = "all_staff", "All staff"
    STAFF_ROLE = "staff_role", "Staff in a role"
    ALL_LEARNERS = "all_learners", "All learners"
    CLASS_LEARNERS = "class_learners", "Learners in a class"
    ALL_GUARDIANS = "all_guardians", "All guardians"
    CLASS_GUARDIANS = "class_guardians", "Guardians of a class"


#: Segments that name a role, and must have one.
ROLE_SEGMENTS = frozenset({AudienceKind.STAFF_ROLE})

#: Segments that name a class-section, and must have one.
CLASS_SEGMENTS = frozenset(
    {AudienceKind.CLASS_LEARNERS, AudienceKind.CLASS_GUARDIANS}
)


class AudienceSegment(TimeStampedModel):
    """
    One clause of an audience, shared by announcements and campaigns.

    Abstract: each side gets its own table so the foreign key stays real, but
    the shape and the validation are defined once.
    """

    kind = models.CharField(max_length=20, choices=AudienceKind.choices)
    role = models.ForeignKey(
        "accounts.Role",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="+",
    )
    class_section = models.ForeignKey(
        "academics.ClassSection",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="+",
    )

    class Meta:
        abstract = True

    def __str__(self):
        if self.role_id:
            return f"{self.get_kind_display()}: {self.role}"
        if self.class_section_id:
            return f"{self.get_kind_display()}: {self.class_section}"
        return self.get_kind_display()


# --------------------------------------------------------------- the notice board


class Announcement(AuditedModel):
    """
    A notice on the board. Legacy `send_notification`.

    ★ BR-MSG-005. `publish_from` and `publish_until` are honoured. Legacy
    collected a publish date, validated it as required, stored it, and then
    every reader query opened with an unused `$date = date('Y-m-d');`.
    """

    title = models.CharField(max_length=200)
    body = models.TextField()
    #: The date the notice is *about* — legacy's `date`, beside `publish_date`.
    notice_date = models.DateField(default=timezone.localdate)

    publish_from = models.DateField(
        default=timezone.localdate,
        help_text="Not shown before this date.",
    )
    publish_until = models.DateField(
        null=True, blank=True, help_text="Not shown after this date. Blank = no end."
    )

    #: Withdrawn rather than deleted, so the record of what was said survives.
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ("-publish_from", "-id")
        indexes = [models.Index(fields=("is_active", "publish_from"))]

    def __str__(self):
        return self.title

    def is_current(self, on=None):
        """★ BR-MSG-005 — the check legacy never made."""
        on = on or timezone.localdate()
        if not self.is_active or self.publish_from > on:
            return False
        return self.publish_until is None or self.publish_until >= on

    @property
    def is_published(self):
        return self.is_current()


class AnnouncementAudience(AudienceSegment):
    announcement = models.ForeignKey(
        Announcement, on_delete=models.CASCADE, related_name="audience"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("announcement", "kind", "role", "class_section"),
                name="uniq_announcement_audience",
            )
        ]


class AnnouncementRead(TimeStampedModel):
    """
    That a person has read a notice.

    ★ BR-MSG-006. Legacy's `read_notification` had three nullable id columns —
    `student_id`, `parent_id`, `staff_id` — no foreign keys, and no uniqueness.
    `updateStatusforStaff()` then looked the read up by `parent_id` while
    inserting `staff_id`, so the duplicate check never matched and every click
    added a row. Here it is one reader, one notice, once, enforced by the
    database.
    """

    announcement = models.ForeignKey(
        Announcement, on_delete=models.CASCADE, related_name="reads"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notice_reads"
    )
    read_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ("-read_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("announcement", "user"), name="uniq_announcement_read"
            )
        ]

    def __str__(self):
        return f"{self.user} read {self.announcement}"


# ------------------------------------------------------------------- campaigns


class Channel(models.TextChoices):
    EMAIL = "email", "Email"
    SMS = "sms", "SMS"
    IN_APP = "in_app", "In-app"


class CampaignStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    QUEUED = "queued", "Queued"
    SENDING = "sending", "Sending"
    SENT = "sent", "Sent"
    #: Every recipient failed.
    FAILED = "failed", "Failed"
    CANCELLED = "cancelled", "Cancelled"


#: A campaign in one of these has been handed to the worker and is no longer
#: editable.
LOCKED_STATUSES = frozenset(
    {
        CampaignStatus.QUEUED,
        CampaignStatus.SENDING,
        CampaignStatus.SENT,
        CampaignStatus.FAILED,
    }
)


class CampaignSource(models.TextChoices):
    MANUAL = "manual", "Composed by a person"
    AUTOMATIC = "automatic", "Raised by an event"


class Campaign(AuditedModel):
    """
    A send. Legacy `messages`, and `admin/Mailsms.php`.

    ★ BR-MSG-001. Legacy checked `email_sms can_view` on `compose()` — the form
    — and nothing at all on the three methods that do the sending.

    ★ BR-MSG-007. Legacy looped over recipients inside the HTTP request calling
    `send_mail()` one at a time, ignored every return value, and then echoed
    `"Message sent successfully"` unconditionally. A send with no SMTP
    configured, no SMS credit and no valid addresses reported success.

    An event notification is a campaign too — one recipient, `source=automatic`,
    carrying the event that raised it. Keeping one pipeline means one delivery
    record, one audit trail, and one answer to "what have we sent this
    guardian?", rather than a second half-built path beside this one.
    """

    title = models.CharField(max_length=200)
    body = models.TextField()

    source = models.CharField(
        max_length=10, choices=CampaignSource.choices, default=CampaignSource.MANUAL,
        db_index=True,
    )
    #: Set when `source` is automatic. A `NotificationEvent` value.
    event = models.CharField(max_length=32, blank=True, db_index=True)

    send_email = models.BooleanField(default=False)
    send_sms = models.BooleanField(default=False)
    #: Delivered to the recipient's notice board rather than out of the school.
    send_in_app = models.BooleanField(default=True)

    status = models.CharField(
        max_length=12, choices=CampaignStatus.choices, default=CampaignStatus.DRAFT,
        db_index=True,
    )
    queued_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    #: Set when the whole run fails before any recipient is attempted.
    error = models.TextField(blank=True)

    class Meta:
        ordering = ("-created_at", "-id")

    def __str__(self):
        return self.title

    @property
    def channels(self):
        return [
            channel
            for channel, on in (
                (Channel.EMAIL, self.send_email),
                (Channel.SMS, self.send_sms),
                (Channel.IN_APP, self.send_in_app),
            )
            if on
        ]

    @property
    def is_editable(self):
        return self.status not in LOCKED_STATUSES


class CampaignAudience(AudienceSegment):
    campaign = models.ForeignKey(
        Campaign, on_delete=models.CASCADE, related_name="audience"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("campaign", "kind", "role", "class_section"),
                name="uniq_campaign_audience",
            )
        ]


class RecipientKind(models.TextChoices):
    STAFF = "staff", "Staff"
    LEARNER = "learner", "Learner"
    GUARDIAN = "guardian", "Guardian"


class DeliveryStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    SENT = "sent", "Sent"
    FAILED = "failed", "Failed"
    #: Resolved into the audience but had no address for this channel.
    SKIPPED = "skipped", "Skipped"


class CampaignRecipient(TimeStampedModel):
    """
    One person, one channel, one outcome.

    ★ BR-MSG-002. This is the record legacy did not keep. `send_group()` wrote
    `'group_list' => json_encode(array())` — a hardcoded empty array — so a
    school could message every parent it had and afterwards have no idea who
    received it, or whether anything arrived.
    """

    campaign = models.ForeignKey(
        Campaign, on_delete=models.CASCADE, related_name="recipients"
    )
    channel = models.CharField(max_length=8, choices=Channel.choices)

    kind = models.CharField(max_length=10, choices=RecipientKind.choices)
    #: Kept as text as well as a key: an address changes, and the record of
    #: where a message actually went must not change with it.
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=254, blank=True)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="campaign_deliveries",
    )
    learner = models.ForeignKey(
        "learners.Learner", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )
    guardian = models.ForeignKey(
        "learners.Guardian", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )
    staff = models.ForeignKey(
        "staff.StaffProfile", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )

    status = models.CharField(
        max_length=8, choices=DeliveryStatus.choices, default=DeliveryStatus.PENDING,
        db_index=True,
    )
    error = models.CharField(max_length=300, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    #: In-app only: an in-app delivery is the recipient's copy, and this is when
    #: they opened it.
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("channel", "name", "id")
        indexes = [models.Index(fields=("campaign", "channel", "status"))]
        constraints = [
            # ★ BR-MSG-003. Legacy appended to `$user_array` per selected group
            # with no deduplication, so somebody in two selected roles — or a
            # learner whose own email is their guardian's — was emailed twice.
            models.UniqueConstraint(
                fields=("campaign", "channel", "address"),
                condition=models.Q(address__gt=""),
                name="uniq_campaign_channel_address",
            ),
            # In-app has no address, so it dedupes on the person instead.
            models.UniqueConstraint(
                fields=("campaign", "channel", "user"),
                condition=models.Q(user__isnull=False),
                name="uniq_campaign_channel_user",
            ),
        ]

    def __str__(self):
        return f"{self.name} <{self.address or '—'}> ({self.channel})"


# --------------------------------------------------------------------- channels


class SmsProvider(models.TextChoices):
    DISABLED = "disabled", "Disabled"
    #: Writes to the log instead of the network. For development.
    CONSOLE = "console", "Console"
    TWILIO = "twilio", "Twilio"
    #: Any gateway that accepts a form-encoded HTTP POST.
    HTTP = "http", "Generic HTTP gateway"


class ChannelSettings(AuditedModel):
    """
    How this school sends, but never what it sends with.

    ★ BR-MSG-008. Legacy stored the **SMTP password** and every SMS gateway API
    token in the database in plain text, and `Emailconfig::index()` rendered the
    stored password straight back into an HTML input. Worse,
    `Smsconfig.php` carries **1 permission check across 8 methods** — on
    `index()` — while the six gateway writers (`twilio()`, `clickatell()`,
    `custom()`, `msgnineone()`, `smscountry()`, `textlocal()`) have **none**, so
    anyone reaching the admin area could rewrite the school's SMS credentials.

    Here credentials come from the environment only. This table holds operating
    choices — which provider, what sender id, whether a channel is on, and the
    daily ceiling — none of which is a secret.
    """

    #: One row. `pk=1` by convention; the service enforces it.
    SINGLETON_PK = 1

    email_enabled = models.BooleanField(default=False)
    #: Shown to a recipient; the address itself comes from DEFAULT_FROM_EMAIL.
    email_from_name = models.CharField(max_length=100, blank=True)

    sms_enabled = models.BooleanField(default=False)
    sms_provider = models.CharField(
        max_length=12, choices=SmsProvider.choices, default=SmsProvider.DISABLED
    )
    sms_sender_id = models.CharField(max_length=32, blank=True)

    #: A blast to the whole school is expensive. Legacy had no ceiling of any
    #: kind, and sent synchronously inside the request.
    daily_sms_cap = models.PositiveIntegerField(default=1000)

    class Meta:
        verbose_name_plural = "channel settings"

    def __str__(self):
        return "Channel settings"


# ----------------------------------------------------------- notification rules


class NotificationEvent(models.TextChoices):
    """
    Events that really fire.

    Legacy's `notification_setting` seeded five types — `student_admission`,
    `exam_result`, `fee_submission`, `absent_attendence` (spelled that way in
    the data) and `login_credential`. Only the events wired to a real trigger
    are listed here: a rule that nothing consults is a switch connected to
    nothing, which is what four of legacy's five amounted to in practice.
    """

    FEE_PAYMENT_RECEIVED = "fee_payment_received", "Fee payment received"
    LEARNER_ABSENT = "learner_absent", "Learner marked absent"


class NotificationRule(AuditedModel):
    """Which channels an event uses. Legacy `notification_setting`."""

    event = models.CharField(
        max_length=32, choices=NotificationEvent.choices, unique=True
    )
    send_email = models.BooleanField(default=False)
    send_sms = models.BooleanField(default=False)
    send_in_app = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("event",)

    def __str__(self):
        return self.get_event_display()

    @property
    def channels(self):
        if not self.is_active:
            return []
        return [
            channel
            for channel, on in (
                (Channel.EMAIL, self.send_email),
                (Channel.SMS, self.send_sms),
                (Channel.IN_APP, self.send_in_app),
            )
            if on
        ]
