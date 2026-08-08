"""
Staff / HR base: departments, designations and staff profiles.

Legacy reference (re-verified against mks/ during Protocol Step 1):

| Legacy               | Here            | Note |
|----------------------|-----------------|------|
| `staff` (47 cols)    | StaffProfile    | payroll + banking fields deferred to Payroll |
| `department`         | Department      | |
| `staff_designation`  | Designation     | |
| `staff_roles`        | User.roles      | already delivered in Foundation |
| resume/joining_letter/resignation_letter/other_document_* | StaffDocument | 4 fixed slots → rows |

Scope note (BR-STF-008): `basic_salary`, `payscale`, `epf_no`, `account_title`,
`bank_*` and `ifsc_code` are NOT modelled here. Salary and banking belong to the
Payroll module, where money is `MoneyField` — legacy stored `basic_salary` as
`varchar(200)`. `epf_no` (Indian Employees' Provident Fund) and `ifsc_code` (an
Indian bank routing code) are dropped outright, as in Learners.
"""

from django.db import models
from django.utils import timezone

from apps.core.models import AuditedModel, SoftDeleteModel


class Gender(models.TextChoices):
    FEMALE = "female", "Female"
    MALE = "male", "Male"
    OTHER = "other", "Other"


class MaritalStatus(models.TextChoices):
    SINGLE = "single", "Single"
    MARRIED = "married", "Married"
    WIDOWED = "widowed", "Widowed"
    SEPARATED = "separated", "Separated"
    UNSPECIFIED = "unspecified", "Not specified"


class ContractType(models.TextChoices):
    PERMANENT = "permanent", "Permanent"
    PROBATION = "probation", "Probation"
    CONTRACT = "contract", "Contract"
    CASUAL = "casual", "Casual"


class Department(AuditedModel):
    """
    Legacy `department`.

    BR-STF-002: legacy also had a SECOND, unrelated department table
    (`fd_department`, used by front office) with different content, and
    `staff.department` was a varchar holding the id as a string — so there was no
    referential integrity between them at all.
    """

    name = models.CharField(max_length=200, unique=True)
    description = models.CharField(max_length=500, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class Designation(AuditedModel):
    """Legacy `staff_designation` — the job title, e.g. Head Teacher."""

    name = models.CharField(max_length=200, unique=True)
    description = models.CharField(max_length=500, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class StaffProfile(SoftDeleteModel):
    """
    An employee. Legacy `staff`.

    BR-STF-001 (Preserve): `employee_id` is unique — legacy did have a
    `UNIQUE KEY employee_id`, one of the few real constraints in that schema.

    BR-STF-002 (Improve): `department` and `designation` are real foreign keys.
    Legacy stored them as `varchar(100)` containing the lookup id as a string —
    and, because the form's placeholder option was never excluded, the literal
    string **'select'** was persisted for several staff. Those rows have no
    department or designation at all.

    Soft-deleted: payroll, attendance and subject allocations reference staff.
    """

    user = models.OneToOneField(
        "accounts.User",
        on_delete=models.PROTECT,
        related_name="staff_profile",
        limit_choices_to={"user_type": "staff"},
    )

    employee_id = models.CharField(max_length=64, unique=True, db_index=True)
    department = models.ForeignKey(
        Department,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="staff",
    )
    designation = models.ForeignKey(
        Designation,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="staff",
    )

    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, choices=Gender.choices, blank=True)
    marital_status = models.CharField(
        max_length=16, choices=MaritalStatus.choices, default=MaritalStatus.UNSPECIFIED
    )

    qualification = models.CharField(max_length=200, blank=True)
    work_experience = models.CharField(max_length=200, blank=True)

    contact_no = models.CharField(max_length=30, blank=True)
    emergency_contact_no = models.CharField(max_length=30, blank=True)
    local_address = models.CharField(max_length=300, blank=True)
    permanent_address = models.CharField(max_length=300, blank=True)

    joined_on = models.DateField(default=timezone.localdate)
    #: BR-STF-005: legacy `date_of_leaving` was `date NOT NULL`, so every serving
    #: staff member carried a zero-date ('0000-00-00'). Nullable here.
    left_on = models.DateField(null=True, blank=True)
    contract_type = models.CharField(
        max_length=16, choices=ContractType.choices, default=ContractType.PERMANENT
    )

    photo = models.ImageField(upload_to="staff/", null=True, blank=True)
    note = models.CharField(max_length=250, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ("user__last_name", "user__first_name")
        indexes = [models.Index(fields=("is_active", "employee_id"))]

    def __str__(self):
        return f"{self.full_name} ({self.employee_id})"

    @property
    def full_name(self):
        return self.user.full_name if self.user_id else self.employee_id

    @property
    def roles(self):
        """
        BR-STF-004. Legacy `Staff_model::checkLogin()` loaded only
        `$roles[0]` into the session, silently dropping every other role a staff
        member held — despite `staff_roles` being a real many-to-many. Foundation
        fixed the resolution; this is where multi-role staff are actually managed.
        """
        return self.user.roles.all() if self.user_id else []


class StaffDocument(AuditedModel):
    """
    BR-STF-007 (Improve). Legacy had four FIXED document slots on the staff row —
    `resume`, `joining_letter`, `resignation_letter` and a single
    `other_document_name`/`other_document_file` pair — so a staff member could
    hold at most one "other" document and nothing could be added without a
    schema change.
    """

    class DocumentType(models.TextChoices):
        RESUME = "resume", "Resume / CV"
        JOINING_LETTER = "joining_letter", "Joining letter"
        RESIGNATION_LETTER = "resignation_letter", "Resignation letter"
        QUALIFICATION = "qualification", "Qualification"
        OTHER = "other", "Other"

    staff = models.ForeignKey(
        StaffProfile, on_delete=models.CASCADE, related_name="documents"
    )
    document_type = models.CharField(
        max_length=32, choices=DocumentType.choices, default=DocumentType.OTHER
    )
    title = models.CharField(max_length=200)
    file = models.FileField(upload_to="staff_docs/")

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.title} ({self.staff.employee_id})"
