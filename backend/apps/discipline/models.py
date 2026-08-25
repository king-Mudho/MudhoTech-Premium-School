"""
Discipline — incidents, what was done about them, and how they ended.

★ **This is the module that never landed.**

`admin/Discipline.php` is the **best-guarded controller in the codebase**. It has
12 `hasPrivilege` calls across 14 methods, and — unlike Uniforms, Dormitory,
Transport, Medical or Sport, every one of which borrows another module's code —
**every check names its own**:

| Code | Calls |
|---|---|
| `incident` | 7 |
| `incident_category` | 3 |
| `incident_type` | 2 |

The code is right. Three things make it unusable anyway:

1. **The three permission codes do not exist in `permission_category`.** So
   `hasPermission('incident-can_view')` can never match, and all 12 correct
   checks deny everyone.

2. **The only way in is a role-*name* string comparison.** `Rbac::hasPrivilege()`
   opens with:

       if ($logged_user_role == 'Super Admin') {
           return true;
       }

   So Discipline is reachable by Super Admin alone — and only because that role
   happens to be *named* "Super Admin". Rename it and the module becomes
   reachable by nobody at all.

3. **The three tables do not exist.** `incident_reports`, `incident_types` and
   `incident_categories` are absent from the database, so even Super Admin's
   queries would fail on the first join.

A correctly-guarded module, gated by a role-name string, against tables that were
never created.

The rest:

* **Two models for the same three absent tables.**
  `application/models/admin/Discipline_model.php` (182 lines) is what the
  controller loads; `application/models/Incidentreport_model.php` (95 lines) is a
  second one, used only by `admin/Bireports.php`.
* `edit_incident_type($id)` checks `incident` `can_edit` — not `incident_type`
  `can_edit`, which is what `incident_types()` and `delete_incident_type()` both
  use for the same resource.
* `get_students_by_class_section()` has no check. With `__construct` it is one of
  only two unguarded methods — a far better ratio than any other module here.
* `reported_to` and `reported_by` are `trim|required` free-text form fields, not
  keys to staff.

Because the tables never existed there is **no legacy data and no parity
baseline**: every decision below is an Improve or a Deprecate against the code.
"""

from django.db import models

from apps.core.models import AuditedModel, SoftDeleteModel


class IncidentCategory(AuditedModel):
    """
    A broad grouping — Behaviour, Attendance, Property, Safeguarding.

    Legacy's `incident_categories`, a table that was never created.
    """

    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=400, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)
        verbose_name_plural = "incident categories"

    def __str__(self):
        return self.name


class Severity(models.TextChoices):
    """
    How serious it is.

    Legacy had no severity at all, so nothing could be triaged or escalated —
    a late arrival and a serious assault were the same kind of row.
    """

    MINOR = "minor", "Minor"
    MODERATE = "moderate", "Moderate"
    SERIOUS = "serious", "Serious"
    CRITICAL = "critical", "Critical"


#: Severities that require a named follow-up before the incident can be closed.
ESCALATED_SEVERITIES = (Severity.SERIOUS, Severity.CRITICAL)


class IncidentType(AuditedModel):
    """
    A specific kind of incident within a category — "Late to class",
    "Damage to property".
    """

    category = models.ForeignKey(
        IncidentCategory, on_delete=models.PROTECT, related_name="types"
    )
    name = models.CharField(max_length=150)
    description = models.CharField(max_length=400, blank=True)
    #: What this normally counts as, unless the reporter says otherwise.
    default_severity = models.CharField(
        max_length=16, choices=Severity.choices, default=Severity.MINOR
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("category__name", "name")
        constraints = [
            models.UniqueConstraint(
                fields=("category", "name"), name="uniq_incident_type_per_category"
            )
        ]

    def __str__(self):
        return f"{self.category.name} — {self.name}"

    @property
    def label(self):
        return str(self)


class IncidentStatus(models.TextChoices):
    OPEN = "open", "Open"
    IN_PROGRESS = "in_progress", "Being dealt with"
    RESOLVED = "resolved", "Resolved"
    WITHDRAWN = "withdrawn", "Withdrawn"


class Incident(SoftDeleteModel):
    """
    Something that happened, who it involved, and what was done.

    ★ Soft-deleted, and never hard-deleted through the API. A behaviour record
    about a child is a record: legacy's `delete_incident_report($id)` removed the
    row outright — though on a table that did not exist, so it never ran.

    `reported_by` and `reported_to` are real people. Legacy had them as
    `trim|required` free-text form fields.
    """

    reference = models.CharField(max_length=32, unique=True, db_index=True)
    learner = models.ForeignKey(
        "learners.Learner", on_delete=models.PROTECT, related_name="incidents"
    )
    #: The class the learner was in at the time, so the record still makes sense
    #: after they move up. Legacy stored `class_id` and `section_id` separately.
    class_section = models.ForeignKey(
        "academics.ClassSection",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="incidents",
    )
    academic_year = models.ForeignKey(
        "schoolsettings.AcademicYear",
        on_delete=models.PROTECT,
        related_name="incidents",
    )
    incident_type = models.ForeignKey(
        IncidentType, on_delete=models.PROTECT, related_name="incidents"
    )
    severity = models.CharField(
        max_length=16, choices=Severity.choices, default=Severity.MINOR
    )
    occurred_on = models.DateField(db_index=True)
    location = models.CharField(max_length=150, blank=True)
    description = models.TextField()

    #: Who saw it and who it was escalated to — both members of staff.
    reported_by = models.ForeignKey(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="incidents_reported",
    )
    reported_to = models.ForeignKey(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="incidents_received",
    )

    status = models.CharField(
        max_length=16, choices=IncidentStatus.choices, default=IncidentStatus.OPEN
    )
    action_taken = models.TextField(blank=True)
    outcome = models.CharField(max_length=400, blank=True)
    resolved_on = models.DateField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="incidents_resolved",
    )
    #: Set when the report was withdrawn rather than resolved.
    withdrawn_reason = models.CharField(max_length=400, blank=True)
    #: Whether the guardian has been told. Legacy had nowhere to record this.
    guardian_informed_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ("-occurred_on", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(resolved_on__isnull=True)
                | models.Q(resolved_on__gte=models.F("occurred_on")),
                name="resolved_not_before_occurred",
            ),
            # A closed incident says how it closed.
            models.CheckConstraint(
                condition=~models.Q(status=IncidentStatus.RESOLVED)
                | models.Q(resolved_on__isnull=False),
                name="resolved_incident_has_a_date",
            ),
        ]
        indexes = [
            models.Index(fields=("learner", "status")),
            models.Index(fields=("status", "severity")),
        ]

    def __str__(self):
        return f"{self.reference} — {self.learner_id}"

    @property
    def is_open(self):
        """Derived from the status — there is no separate flag."""
        return self.status in (IncidentStatus.OPEN, IncidentStatus.IN_PROGRESS)

    @property
    def needs_follow_up(self):
        """A serious or critical incident that nobody has closed."""
        return self.is_open and self.severity in ESCALATED_SEVERITIES


class IncidentAction(AuditedModel):
    """
    A step taken on an incident — a note, a sanction, a meeting.

    ★ Legacy had a single `action_taken` text column that each edit overwrote,
    so an incident could show only its most recent handling. This is append-only
    in practice: entries are added, and the incident's own `action_taken`
    summarises them.
    """

    incident = models.ForeignKey(
        Incident, on_delete=models.CASCADE, related_name="actions"
    )
    taken_on = models.DateField(db_index=True)
    action = models.CharField(max_length=400)
    detail = models.TextField(blank=True)
    taken_by = models.ForeignKey(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="incident_actions",
    )

    class Meta:
        ordering = ("incident", "taken_on", "id")

    def __str__(self):
        return f"{self.incident_id}: {self.action}"
