"""
Certificates and ID cards — the templates, and the record of what was issued.

★ **Producing the documents is unguarded. Only looking at the list is checked.**

| Controller | Checks | Methods |
|---|---|---|
| `admin/Certificate.php` | 6 | 7 |
| `admin/Studentidcard.php` | 3 | 6 |
| `admin/Generatecertificate.php` | **1** | 6 |
| `admin/Generateidcard.php` | **1** | 5 |

The two *generation* controllers — the ones that actually produce documents —
have a check on `index()` and nothing else. `search()`, `generatemultiple()`,
`generatemultipledd()` and, worst, `generate()` all run ungated:

    public function generate($student, $class, $certificate) {
        $certificateResult = $this->Generatecertificate_model->getcertificatebyid($certificate);
        $resultlist = $this->student_model->searchByClassStudent($class, $student);
        ...
        $this->load->view('admin/certificate/transfercertificate', $data);
    }

The learner id comes **straight off the URL**, with no permission check and no
ownership test. Any authenticated admin-area user can produce a transfer
certificate for any learner by walking ids. `Studentidcard::delete($id)` has no
check either, though `Certificate::delete($id)` does.

★ **`design_certificate` is missing from the database because its checks were
commented out.**

    // if(!$this->rbac->hasPrivilege('design_certificate','can_view')){
    //      access_denied();
    //      }

Both occurrences — in `Certificate::index()` and `::view1()` — are commented
out. This is the same "code not in the DB" symptom as Discipline with the
**opposite** consequence: there, live checks named absent codes and denied
everyone; here the checks were disabled, so those paths run with no gate at all.
The other four codes (`student_certificate`, `student_id_card`,
`generate_certificate`, `generate_id_card`) do exist.

★ **Nothing records that a certificate was ever issued.**

`certificates` and `id_card` hold **templates**. There is no table anywhere —
checked across the whole dump — that records a document having been produced for
a learner: not when, not by whom, not from which template. A school cannot
answer "did we ever issue this child a transfer certificate?"

The rest:

* `certificates.created_at varchar(100)` **and** `updated_at varchar(100)` —
  both dates as text. `id_card` has no timestamps at all.
* `created_for tinyint(1) COMMENT '1 = staff, 2 = students'` — MySQL's boolean
  type holding a two-valued enum, with the meaning living in a **SQL comment**.
* `id_card` carries **nine `enable_* tinyint(1)` columns**, one per field to
  print, so adding a field to an ID card requires a schema migration.
* `id_card.school_name varchar(100)` and `.school_address varchar(500)`
  duplicate the school profile onto every template, so renaming the school
  leaves old cards wrong.
* Layout is loose unitless integers — `header_height`, `content_height`,
  `footer_height`, `content_width`, `enable_image_height`.
* Both tables contain only the **vendor's sample row**: "Mount Carmel School",
  "110 Kings Street, CA", `samplelogo12.png`.
"""

import secrets

from django.conf import settings
from django.db import models

from apps.certificates.designs import CERTIFICATE_DESIGN_CHOICES, ID_CARD_DESIGN_CHOICES
from apps.core.models import AuditedModel, SoftDeleteModel


def new_verification_token() -> str:
    """
    16 URL-safe characters (96 random bits). Opaque: it carries no serial,
    database id or personal data, so a QR code reveals nothing by itself.
    """
    return secrets.token_urlsafe(12)


class TemplateStatus(models.TextChoices):
    """
    BR-CRT-020. Where a design is in review. Only an approved design issues
    anything. Retiring is separate (`is_active`), so a retired design keeps
    the approval it had and its history.
    """

    DRAFT = "draft", "Draft"
    IN_REVIEW = "in_review", "In review"
    APPROVED = "approved", "Approved"


class Audience(models.TextChoices):
    """
    Who a template is for.

    ★ Legacy's `created_for tinyint(1) COMMENT '1 = staff, 2 = students'` — a
    boolean column type holding a two-valued enum, documented only in a comment
    the application never reads.
    """

    LEARNER = "learner", "Learners"
    STAFF = "staff", "Staff"


#: Placeholders a certificate body may contain. Legacy accepted any `[token]`
#: and silently left unknown ones in the output.
LEARNER_TOKENS = {
    "name": "Learner's full name",
    "admission_no": "Admission number",
    "first_name": "First name",
    "last_name": "Last name",
    "dob": "Date of birth",
    "gender": "Gender",
    "class": "Class-section",
    "guardian": "Guardian's name",
    "address": "Current address",
    "admitted_on": "Date of admission",
    "issued_on": "Date this document was issued",
    "school_name": "School name, from the school profile",
    "serial": "This document's serial number",
}

STAFF_TOKENS = {
    "name": "Staff member's full name",
    "employee_id": "Employee ID",
    "first_name": "First name",
    "last_name": "Last name",
    "designation": "Designation",
    "department": "Department",
    "joined_on": "Date joined",
    "issued_on": "Date this document was issued",
    "school_name": "School name, from the school profile",
    "serial": "This document's serial number",
}


class Signatory(AuditedModel):
    """
    Someone authorised to sign the school's certificates, with their signature.

    The signature is held here as a re-encoded PNG (see `branding.py`), never at
    a public media URL. A layout places it with a signature element; an issued
    certificate freezes it inside its artwork. Deactivating a signatory stops
    new certificates using them; documents already issued keep their artwork.
    """

    name = models.CharField(max_length=120)
    #: e.g. "Headteacher", "Head of Sport".
    title = models.CharField(max_length=120)
    signature_png = models.BinaryField()
    width_px = models.PositiveIntegerField()
    height_px = models.PositiveIntegerField()
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return f"{self.name}, {self.title}"


class CertificateLayout(AuditedModel):
    """
    A certificate layout made in the template editor.

    The layout itself only names the work; every save is a new, unchangeable
    `CertificateLayoutVersion`. Templates point at one exact version, so
    editing a layout never restyles a template (or what it issues) until
    someone chooses the newer version for that template.
    """

    class Kind(models.TextChoices):
        CERTIFICATE = "certificate", "Certificate"
        ID_CARD = "id_card", "ID card"

    name = models.CharField(max_length=150, unique=True)
    description = models.CharField(max_length=300, blank=True)
    #: Set when the layout is created and never changed: a certificate layout
    #: has one A4 side, an ID-card layout a CR80 front and back.
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.CERTIFICATE)
    is_archived = models.BooleanField(default=False)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name

    @property
    def latest_version(self):
        return self.versions.order_by("-number").first()


class CertificateLayoutVersion(models.Model):
    """One saved state of a layout. Never edited after it is written."""

    layout = models.ForeignKey(CertificateLayout, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField()
    page = models.CharField(max_length=20)
    #: "none", "frame" or "design:<pack key>".
    background = models.CharField(max_length=60)
    primary = models.CharField(max_length=7)
    accent = models.CharField(max_length=7)
    #: Validated by `layouts.validate_layout`; never raw markup.
    elements = models.JSONField(default=list)
    #: ID cards only: the back of the card. Empty for certificates.
    back_background = models.CharField(max_length=60, blank=True)
    back_elements = models.JSONField(default=list, blank=True)
    note = models.CharField(max_length=200, blank=True)
    engine_revision = models.CharField(max_length=40)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("layout", "-number")
        constraints = [
            models.UniqueConstraint(fields=("layout", "number"), name="uniq_layout_version_number"),
        ]

    def __str__(self):
        return f"{self.layout.name} v{self.number}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValueError("A layout version cannot be changed; save a new version instead.")
        super().save(*args, **kwargs)

    def as_layout(self) -> dict:
        """A copy: editing it can never change this (immutable) version in memory."""
        import copy

        return {"page": self.page, "background": self.background, "primary": self.primary,
                "accent": self.accent, "elements": copy.deepcopy(self.elements),
                "back_background": self.back_background,
                "back_elements": copy.deepcopy(self.back_elements or [])}


class CertificateTemplate(AuditedModel):
    """
    The wording and layout of a certificate.

    Legacy's `certificates`. The school's own name is **not** stored here — it
    comes from the school profile, so renaming the school does not leave old
    templates wrong.
    """

    name = models.CharField(max_length=150, unique=True)
    audience = models.CharField(
        max_length=8, choices=Audience.choices, default=Audience.LEARNER
    )
    #: The wording, with `[token]` placeholders. Validated against the token
    #: registry for the audience — legacy accepted any token and printed
    #: unknown ones literally.
    body = models.TextField()

    left_header = models.CharField(max_length=150, blank=True)
    center_header = models.CharField(max_length=150, blank=True)
    right_header = models.CharField(max_length=150, blank=True)
    left_footer = models.CharField(max_length=150, blank=True)
    center_footer = models.CharField(max_length=150, blank=True)
    right_footer = models.CharField(max_length=150, blank=True)

    background_image = models.ImageField(
        upload_to="certificates/", null=True, blank=True
    )
    #: Millimetres, named as such. Legacy had unitless `header_height` ints.
    header_height_mm = models.PositiveSmallIntegerField(default=30)
    content_height_mm = models.PositiveSmallIntegerField(default=180)
    footer_height_mm = models.PositiveSmallIntegerField(default=30)
    content_width_mm = models.PositiveSmallIntegerField(default=180)

    include_photo = models.BooleanField(default=False)
    photo_height_mm = models.PositiveSmallIntegerField(default=35)

    #: One of the twelve print designs from the design pack. Blank keeps the
    #: plain layout (headers, body, footers) used before the pack existed.
    design = models.CharField(
        max_length=40, choices=CERTIFICATE_DESIGN_CHOICES, blank=True
    )
    #: Heading printed on the design. Blank uses the design's own title.
    design_title = models.CharField(max_length=120, blank=True)
    #: A layout from the template editor, pinned to one version. Exclusive
    #: with `design`.
    layout_version = models.ForeignKey(
        CertificateLayoutVersion, null=True, blank=True, on_delete=models.PROTECT,
        related_name="templates",
    )

    #: Retired designs are inactive. Retiring and reinstating go through
    #: `template_lifecycle`, which records them.
    is_active = models.BooleanField(default=True)
    status = models.CharField(max_length=10, choices=TemplateStatus.choices, default=TemplateStatus.DRAFT)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name

    @property
    def tokens(self):
        """The placeholders this template's audience allows."""
        return LEARNER_TOKENS if self.audience == Audience.LEARNER else STAFF_TOKENS


#: The fields an ID card may show. Legacy froze these into nine `enable_*`
#: columns, so adding one meant a schema migration.
ID_CARD_FIELDS = {
    "admission_no": "Admission number",
    "name": "Name",
    "class": "Class",
    "guardian": "Guardian's name",
    "address": "Address",
    "phone": "Phone",
    "dob": "Date of birth",
    "blood_group": "Blood group",
    "employee_id": "Employee ID",
    "designation": "Designation",
}

#: Never printed on a designed card (design standards: keep home addresses,
#: birth dates, medical records and guardian contacts off cards).
ID_CARD_PRIVATE_FIELDS = frozenset({"address", "phone", "dob", "blood_group", "guardian"})


class IdCardTemplate(AuditedModel):
    """
    The design of an ID card.

    ★ Which fields to print is a **set**, not nine boolean columns. Legacy's
    `id_card` had `enable_admission_no`, `enable_student_name`, `enable_class`,
    `enable_fathers_name`, `enable_mothers_name`, `enable_address`,
    `enable_phone`, `enable_dob` and `enable_blood_group` — so printing one more
    thing required a migration.

    The school's name, address and logo are **not** copied here: they come from
    the school profile. Legacy duplicated them onto every template, so renaming
    the school left old cards wrong.
    """

    name = models.CharField(max_length=150, unique=True)
    audience = models.CharField(
        max_length=8, choices=Audience.choices, default=Audience.LEARNER
    )
    title = models.CharField(max_length=150, blank=True)
    #: Keys from ID_CARD_FIELDS. Validated on save by the service.
    visible_fields = models.JSONField(default=list, blank=True)

    background_image = models.ImageField(upload_to="idcards/", null=True, blank=True)
    signature_image = models.ImageField(upload_to="idcards/", null=True, blank=True)
    header_colour = models.CharField(max_length=9, default="#595959")
    #: How long a card is valid for. Legacy had no notion of expiry.
    valid_months = models.PositiveSmallIntegerField(default=12)
    #: One of the four card designs (front and back) from the design pack.
    design = models.CharField(max_length=40, choices=ID_CARD_DESIGN_CHOICES, blank=True)
    #: An ID-card layout from the template editor, pinned to one version.
    #: Exclusive with `design`.
    layout_version = models.ForeignKey(
        CertificateLayoutVersion, null=True, blank=True, on_delete=models.PROTECT,
        related_name="card_templates",
    )

    is_active = models.BooleanField(default=True)
    status = models.CharField(max_length=10, choices=TemplateStatus.choices, default=TemplateStatus.DRAFT)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class TemplateEvent(models.Model):
    """
    One step in a design's review history: who did what, when, and why.
    Never edited; deleted only with a design that never issued anything.
    """

    class Action(models.TextChoices):
        CREATED = "created", "Created"
        CHANGED = "changed", "Changed"
        SUBMITTED = "submitted", "Submitted for review"
        WITHDRAWN = "withdrawn", "Withdrawn from review"
        APPROVED = "approved", "Approved"
        RETURNED = "returned", "Returned for changes"
        RETIRED = "retired", "Retired"
        REINSTATED = "reinstated", "Reinstated"
        UPGRADED = "upgraded", "Approved when review began"

    certificate_template = models.ForeignKey(
        CertificateTemplate, null=True, blank=True, on_delete=models.CASCADE, related_name="events",
    )
    id_card_template = models.ForeignKey(
        IdCardTemplate, null=True, blank=True, on_delete=models.CASCADE, related_name="events",
    )
    action = models.CharField(max_length=12, choices=Action.choices)
    #: The design's status after this step.
    status = models.CharField(max_length=10, choices=TemplateStatus.choices)
    note = models.CharField(max_length=500, blank=True)
    #: For `changed`: the names of the fields that changed.
    fields = models.JSONField(default=list, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "id")
        constraints = [
            models.CheckConstraint(
                name="template_event_one_template",
                condition=(
                    models.Q(certificate_template__isnull=False, id_card_template__isnull=True)
                    | models.Q(certificate_template__isnull=True, id_card_template__isnull=False)
                ),
            ),
        ]

    def __str__(self):
        return f"{self.get_action_display()} ({self.created_at:%Y-%m-%d})"


class DocumentKind(models.TextChoices):
    CERTIFICATE = "certificate", "Certificate"
    ID_CARD = "id_card", "ID card"


class IssuedDocument(SoftDeleteModel):
    """
    ★ **The record legacy did not have.**

    `certificates` and `id_card` hold templates. Nothing anywhere recorded that
    a document had been produced — not when, not by whom, not from which
    template. A school could not answer "did we ever issue this child a transfer
    certificate?"

    The rendered text is stored with the issue, so a reissue is provably
    identical or provably different: editing the template afterwards cannot
    restate what was handed over.
    """

    serial = models.CharField(max_length=32, unique=True, db_index=True)
    kind = models.CharField(max_length=16, choices=DocumentKind.choices)

    #: Exactly one of these is set — enforced by a check constraint.
    learner = models.ForeignKey(
        "learners.Learner",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="issued_documents",
    )
    staff = models.ForeignKey(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="issued_documents",
    )

    certificate_template = models.ForeignKey(
        CertificateTemplate,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="issues",
    )
    id_card_template = models.ForeignKey(
        IdCardTemplate,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="issues",
    )

    issued_on = models.DateField(db_index=True)
    issued_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="documents_issued",
    )
    #: What the recipient was actually given, with the tokens already resolved.
    rendered_body = models.TextField(blank=True)
    #: Print settings captured with the issue, so later template edits cannot
    #: restyle a previously issued document.
    rendered_design = models.JSONField(default=dict, blank=True)
    #: For an ID card. Legacy had no expiry at all.
    valid_until = models.DateField(null=True, blank=True)

    #: A document can be revoked — a certificate issued in error, a lost card.
    revoked_on = models.DateField(null=True, blank=True)
    revoked_reason = models.CharField(max_length=400, blank=True)
    note = models.CharField(max_length=250, blank=True)

    #: Opaque token behind the public verification link and QR code. Null only
    #: for rows that existed before verification; a migration backfills them.
    verification_token = models.CharField(
        max_length=32, unique=True, null=True, editable=False,
        default=new_verification_token,
    )
    #: The finished artwork, frozen at issue (front, and back for ID cards).
    #: Empty for documents issued from a plain, design-less template.
    rendered_svg = models.TextField(blank=True)
    rendered_svg_back = models.TextField(blank=True)
    #: SHA-256 of the frozen artwork, so a copy can be checked against the issue.
    artwork_sha256 = models.CharField(max_length=64, blank=True)
    #: Client-supplied key that makes a repeated "issue" request return the
    #: document already issued instead of issuing a second one.
    request_key = models.CharField(max_length=64, unique=True, null=True, blank=True)

    class Meta:
        ordering = ("-issued_on", "-id")
        constraints = [
            # A document belongs to a learner or a staff member, never both and
            # never neither.
            models.CheckConstraint(
                condition=(
                    models.Q(learner__isnull=False, staff__isnull=True)
                    | models.Q(learner__isnull=True, staff__isnull=False)
                ),
                name="document_has_one_recipient",
            ),
            models.CheckConstraint(
                condition=models.Q(revoked_on__isnull=True)
                | models.Q(revoked_on__gte=models.F("issued_on")),
                name="revoked_not_before_issued",
            ),
        ]
        indexes = [
            models.Index(fields=("learner", "kind")),
            models.Index(fields=("kind", "issued_on")),
        ]

    def __str__(self):
        return f"{self.serial} ({self.get_kind_display()})"

    @property
    def is_valid(self):
        """
        Whether the document still stands. Derived — there is no flag.
        """
        from django.utils import timezone

        if self.revoked_on is not None:
            return False
        if self.valid_until is not None:
            return self.valid_until >= timezone.localdate()
        return True

    @property
    def recipient_name(self):
        if self.learner_id:
            return self.learner.full_name
        return self.staff.full_name if self.staff_id else ""
