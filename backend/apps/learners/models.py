"""
Learner information: learners, guardians, enrolment, documents.

Legacy reference (re-verified against mks/ during Protocol Step 1):

| Legacy                 | Here                       | Note |
|------------------------|----------------------------|------|
| `students` (57 cols)   | Learner + Guardian + …     | god table, split here |
| `student_session`      | Enrolment                  | the real "in class X in year Y" record |
| `users` role='parent'  | Guardian.user              | one login per family in legacy |
| `student_doc`          | LearnerDocument            | |
| `categories`           | LearnerCategory            | |
| `school_houses`        | House                      | |
| `student_sibling`      | — DROPPED                  | dead table, no code references (BR-LRN-005) |

Fields deliberately not carried forward: `rte`, `cast`, `adhar_no`, `samagra_id`,
`ifsc_code`. These come from the Indian codebase this system was forked from
(Right to Education, caste, Aadhaar, a Madhya Pradesh scheme, and an Indian bank
routing code) and have no meaning for a Zimbabwean school. Recorded as
BR-LRN-010; raise with the owner if any were being repurposed.
"""

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.academics.models import ClassSection
from apps.core.models import AuditedModel, SoftDeleteModel
from apps.schoolsettings.models import AcademicYear
from apps.learners.storage import PrivateAdmissionStorage


class Gender(models.TextChoices):
    FEMALE = "female", "Female"
    MALE = "male", "Male"
    OTHER = "other", "Other"


class GuardianRelationship(models.TextChoices):
    MOTHER = "mother", "Mother"
    FATHER = "father", "Father"
    GUARDIAN = "guardian", "Guardian"
    OTHER = "other", "Other"


class LearnerCategory(AuditedModel):
    """Legacy `categories`."""

    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)
        verbose_name_plural = "learner categories"

    def __str__(self):
        return self.name


class House(AuditedModel):
    """Legacy `school_houses`."""

    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=400, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class Guardian(AuditedModel):
    """
    A parent or guardian, as a first-class record.

    BR-LRN-003 (Improve). Legacy denormalised father/mother/guardian name, phone,
    occupation and photo into ~15 columns on `students`, and linked the family to
    a single `users` row (role='parent') through `students.parent_id`. That made
    one guardian account per family and no way to record two contactable parents
    separately, or to share a guardian across families.

    Here a Guardian is its own record, linked to learners many-to-many through
    LearnerGuardian.
    """

    user = models.OneToOneField(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="guardian_profile",
        limit_choices_to={"user_type": "guardian"},
    )
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    occupation = models.CharField(max_length=150, blank=True)
    address = models.TextField(blank=True)
    photo = models.ImageField(upload_to="guardians/", null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("last_name", "first_name")

    def __str__(self):
        return self.full_name

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()


class Learner(SoftDeleteModel):
    """
    A pupil. Legacy `students`, minus guardian data and minus the enrolment
    fields that belong on Enrolment.

    BR-LRN-001: `admission_no` is unique at the DATABASE level. Legacy validated
    it only in the form (`is_unique[students.admission_no]`) with no constraint
    behind it, so two concurrent admissions could take the same number.

    Financial and academic history hangs off a learner, so this model is
    soft-deleted — a learner is never destroyed, only withdrawn.
    """

    user = models.OneToOneField(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="learner_profile",
        limit_choices_to={"user_type": "learner"},
    )

    admission_no = models.CharField(max_length=64, unique=True, db_index=True)
    first_name = models.CharField(max_length=100)
    middle_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100)
    #: BR-LRN-008: legacy stored dob and admission_date as varchar(100).
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, choices=Gender.choices)
    nationality = models.CharField(max_length=100, blank=True)
    country_of_birth = models.CharField(max_length=100, blank=True)
    place_of_birth = models.CharField(max_length=150, blank=True)
    home_language = models.CharField(max_length=100, blank=True)
    other_languages = models.CharField(max_length=250, blank=True)
    admitted_on = models.DateField(default=timezone.localdate)

    category = models.ForeignKey(
        LearnerCategory,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="learners",
    )
    house = models.ForeignKey(
        House, null=True, blank=True, on_delete=models.PROTECT, related_name="learners"
    )

    photo = models.ImageField(upload_to="learners/", null=True, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    blood_group = models.CharField(max_length=8, blank=True)
    religion = models.CharField(max_length=100, blank=True)
    current_address = models.TextField(blank=True)
    permanent_address = models.TextField(blank=True)
    previous_school = models.TextField(blank=True)
    note = models.CharField(max_length=250, blank=True)

    guardians = models.ManyToManyField(
        Guardian, through="LearnerGuardian", related_name="learners"
    )

    is_active = models.BooleanField(default=True, db_index=True)
    #: Legacy `disable_at`, as a real timestamp.
    deactivated_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ("last_name", "first_name")
        indexes = [models.Index(fields=("is_active", "last_name"))]

    def __str__(self):
        return f"{self.full_name} ({self.admission_no})"

    @property
    def full_name(self):
        return " ".join(part for part in (self.first_name, self.middle_name, self.last_name) if part)

    @property
    def primary_guardian(self):
        link = self.guardian_links.filter(is_primary=True).select_related("guardian").first()
        return link.guardian if link else None

    def siblings(self):
        """
        BR-LRN-005 (Improve).

        Legacy derived siblings from `students.parent_id` — which meant siblings
        existed only if they shared one parent login — while a `student_sibling`
        table sat entirely unused (no code references it). Here siblings are
        learners who share at least one guardian.
        """
        return (
            Learner.objects.filter(guardian_links__guardian__in=self.guardians.all())
            .exclude(pk=self.pk)
            .distinct()
        )


class LearnerGuardian(AuditedModel):
    """Join between a learner and a guardian, carrying the relationship."""

    learner = models.ForeignKey(
        Learner, on_delete=models.CASCADE, related_name="guardian_links"
    )
    guardian = models.ForeignKey(
        Guardian, on_delete=models.CASCADE, related_name="learner_links"
    )
    relationship = models.CharField(
        max_length=16, choices=GuardianRelationship.choices, default=GuardianRelationship.GUARDIAN
    )
    #: The contact of record. Exactly one per learner.
    is_primary = models.BooleanField(default=False)

    class Meta:
        ordering = ("-is_primary", "guardian__last_name")
        constraints = [
            models.UniqueConstraint(
                fields=("learner", "guardian"), name="uniq_learner_guardian"
            ),
            models.UniqueConstraint(
                fields=("learner",),
                condition=models.Q(is_primary=True),
                name="uniq_primary_guardian_per_learner",
            ),
        ]

    def __str__(self):
        return f"{self.guardian} → {self.learner} ({self.relationship})"


class Enrolment(AuditedModel):
    """
    A learner's placement in a class-section for one academic year.
    Legacy `student_session`.

    BR-LRN-006 (Preserve): this is the record that answers "which class is this
    learner in, in which year". Nearly every downstream module joins through it.

    BR-LRN-009 (Improve): legacy `student_session` also carried `transport_fees`
    and `fees_discount` as floats, and duplicated `route_id`/`hostel_room_id`
    which ALSO existed on `students`. Money and logistics do not belong on an
    enrolment record — they arrive with Billing and Transport as their own rows.
    """

    learner = models.ForeignKey(
        Learner, on_delete=models.CASCADE, related_name="enrolments"
    )
    academic_year = models.ForeignKey(
        AcademicYear, on_delete=models.PROTECT, related_name="enrolments"
    )
    class_section = models.ForeignKey(
        ClassSection, on_delete=models.PROTECT, related_name="enrolments"
    )
    roll_no = models.CharField(max_length=32, blank=True)
    enrolled_on = models.DateField(default=timezone.localdate)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("-academic_year__start_date", "class_section", "roll_no")
        constraints = [
            # BR-LRN-011: a learner is enrolled once per academic year.
            models.UniqueConstraint(
                fields=("learner", "academic_year"), name="uniq_enrolment_per_year"
            ),
            models.UniqueConstraint(
                fields=("academic_year", "class_section", "roll_no"),
                condition=~models.Q(roll_no=""),
                name="uniq_roll_no_per_class_year",
            ),
        ]
        indexes = [
            models.Index(fields=("academic_year", "class_section")),
            models.Index(fields=("learner", "academic_year")),
        ]

    def __str__(self):
        return f"{self.learner.full_name} · {self.class_section} · {self.academic_year.name}"


class LearnerDocument(AuditedModel):
    """Legacy `student_doc`."""

    learner = models.ForeignKey(
        Learner, on_delete=models.CASCADE, related_name="documents"
    )
    title = models.CharField(max_length=200)
    file = models.FileField(upload_to="learner_docs/")

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.title} ({self.learner.admission_no})"


class AdmissionApplication(AuditedModel):
    """A decision for one placement; it never replaces the learner identity."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        REVIEW = "review", "Under review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    class AdmissionType(models.TextChoices):
        NEW = "new", "New"
        TRANSFER = "transfer", "Transfer"
        RETURNING = "returning", "Returning"

    revision = models.PositiveBigIntegerField(default=1, editable=False)
    learner = models.ForeignKey(Learner, on_delete=models.PROTECT, related_name="admission_applications")
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="admission_applications")
    term = models.ForeignKey("schoolsettings.AcademicTerm", on_delete=models.PROTECT, related_name="admission_applications")
    class_section = models.ForeignKey(ClassSection, on_delete=models.PROTECT, related_name="admission_applications")
    admission_type = models.CharField(max_length=12, choices=AdmissionType.choices)
    school_level = models.CharField(max_length=12, choices=(("primary", "Primary"), ("secondary", "Secondary")))
    boarding = models.BooleanField(default=False)
    transport_required = models.BooleanField(default=False)
    fee_responsible_guardian = models.ForeignKey(Guardian, null=True, blank=True, on_delete=models.PROTECT, related_name="fee_responsible_applications")
    previous_school_name = models.CharField(max_length=200, blank=True)
    previous_grade = models.CharField(max_length=100, blank=True)
    transfer_reason = models.TextField(blank=True)
    academic_summary = models.TextField(blank=True)
    transport_requirements = models.TextField(blank=True)
    boarding_requirements = models.TextField(blank=True)
    remarks = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True)
    decision_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="admission_decisions")
    rejection_reason = models.TextField(blank=True)
    enrolment = models.OneToOneField(Enrolment, null=True, blank=True, on_delete=models.PROTECT, related_name="admission_application")

    class Meta:
        ordering = ("-created_at", "-id")


class AdmissionEmergencyContact(AuditedModel):
    application = models.ForeignKey(AdmissionApplication, on_delete=models.PROTECT, related_name="emergency_contacts")
    full_name = models.CharField(max_length=200)
    relationship = models.CharField(max_length=100)
    phone = models.CharField(max_length=30)
    alternative_phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    priority = models.PositiveSmallIntegerField(default=1)
    authorised_to_collect = models.BooleanField(default=False)

    class Meta:
        ordering = ("priority", "id")
        constraints = [models.UniqueConstraint(fields=("application", "priority"), name="uniq_admission_contact_priority")]


class AdmissionApplicationEvent(models.Model):
    application = models.ForeignKey(AdmissionApplication, on_delete=models.PROTECT, related_name="events")
    action = models.CharField(max_length=24)
    note = models.TextField(blank=True)
    details = models.JSONField(default=dict, blank=True)
    actor = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="admission_application_events")
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ("occurred_at", "id")


class AdmissionConsentKind(models.TextChoices):
    ENROLMENT = "enrolment", "Enrolment"
    RULES = "rules", "School rules"
    PRIVACY = "privacy", "Privacy notice"
    MEDICAL = "medical", "Emergency medical treatment"
    MEDIA = "media", "Media publication"
    TRIP = "trip", "Educational trips"


class AdmissionConsent(AuditedModel):
    revision = models.PositiveBigIntegerField(default=1, editable=False)
    application = models.ForeignKey(AdmissionApplication, on_delete=models.PROTECT, related_name="consents")
    guardian = models.ForeignKey(Guardian, on_delete=models.PROTECT, related_name="admission_consents")
    kind = models.CharField(max_length=30, choices=AdmissionConsentKind.choices)
    granted = models.BooleanField()
    version = models.CharField(max_length=100)
    recorded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("application", "kind"), name="uniq_admission_consent_kind")]


class AdmissionDocument(AuditedModel):
    application = models.ForeignKey(AdmissionApplication, on_delete=models.PROTECT, related_name="admission_documents")
    document_type = models.CharField(max_length=40, choices=(("birth_certificate", "Birth certificate"), ("photo", "Photograph"), ("guardian_id", "Guardian identification"), ("school_report", "Previous school report"), ("transfer_letter", "Transfer letter"), ("exam_results", "Examination results"), ("residence", "Proof of residence"), ("guardianship", "Guardianship document"), ("application_form", "Application form"), ("consent", "Consent form"), ("other", "Other")))
    title = models.CharField(max_length=200)
    file = models.FileField(storage=PrivateAdmissionStorage(), upload_to="documents/")
    verified_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="verified_admission_documents")
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
