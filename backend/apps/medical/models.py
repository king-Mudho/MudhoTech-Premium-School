"""
Medical — practitioners, allergies, alerts and health records.

★ **The delete button on every medical screen deletes a department.**

All three controllers do the same thing:

    // Medical.php, Medical_details.php, Allergies.php
    function delete($id) {
        if (!$this->rbac->hasPrivilege('class', 'can_delete')) { access_denied(); }
        $this->departments_model->remove($id);
        redirect('medical');
    }

`Departments_model::remove()` is `DELETE FROM fd_department WHERE id = $id`. So
pressing delete on a practitioner, a medical detail or an allergy **deletes a
department by that id** and leaves the medical row untouched. Each medical model
has a correct `remove($id)` of its own — it is dead code, called by nothing.

★ **Health records are gated on the Academics `class` permission.**

All **six** `hasPrivilege` calls across the three controllers name `class`, and
only role 1 (Admin) holds `class` among the live roles (Blueprint §4.3). Two
things follow that are worse than the borrowed code:

* Creating a health record happens inside `index()`, gated on `can_view` — so
  **view permission on the class structure is enough to write one**.
* `edit($id)` has **no permission check at all**, in all three controllers.
  That is 6 checks across 12 methods.

The rest:

* **There are no keys between the three tables.** `medical_details.student_id`,
  `.doctor` and `.allergy` are all `varchar(200)` — free text — even though
  `medical` (practitioners) and `allergies` both exist as tables to point at.
* **No audit trail whatsoever.** Neither `medical`, `medical_details` nor
  `allergies` has a `created_at`, an `updated_at`, or any record of who wrote or
  read a row. This is health data.
* `date_captured` is `varchar(200)` in `medical` and `varchar(20)` in
  `medical_details` — the same field, two widths — and both are written as
  `date('d-m-Y h:i:sa')`, which produces a 21-character string such as
  `21-08-2026 01:23:45pm`. In the `varchar(20)` column that is **one character
  too long**.
* `period` and `status` are `varchar(200)` free text with no defined meaning.
* `active int(11)` stands in for a boolean, and `allergies.allergies` is a column
  named after its own table.
* `add()` is one function doing insert-or-update on the presence of `id`, and
  `Medical_model::update($id)` is a **getter** — it runs a SELECT.
* Copy-paste residue: `$data['title'] = 'Cashbook_details';` sits in the delete
  methods of both `Medical_details.php` and `Allergies.php`.
* All three tables are **empty in the production data**: the module was built and
  never used.

★ **What a teacher needs to know is not the whole record.**

A class teacher must know that a child carries an adrenaline pen. They do not
need the consultation history, the diagnosis or the practitioner's notes. Legacy
had one undifferentiated record and one borrowed permission, so the only options
were everything or nothing.

`MedicalAlert` is the safety-critical layer — what to watch for and what to do —
and it is what `medical.alert` grants. `MedicalRecord` is the clinical detail,
behind `medical.record`, and every read of one is logged.
"""

from django.db import models

from apps.core.models import AuditedModel, SoftDeleteModel


class MedicalPractitioner(AuditedModel):
    """
    A doctor or practice the school refers to.

    Legacy's `medical` table, but a real record: `date_captured varchar(200)` is
    replaced by the audit timestamps every model here carries.
    """

    name = models.CharField(max_length=150)
    practice_name = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=400, blank=True)
    notes = models.CharField(max_length=400, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class AllergyType(AuditedModel):
    """
    An allergy the school recognises — peanuts, penicillin, bee stings.

    Legacy's `allergies` table had a column named `allergies` and an
    `active int(11)`, and nothing pointed at it: `medical_details.allergy` was a
    `varchar(200)` typed by hand each time.
    """

    name = models.CharField(max_length=150, unique=True)
    description = models.CharField(max_length=400, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class AlertKind(models.TextChoices):
    ALLERGY = "allergy", "Allergy"
    CONDITION = "condition", "Ongoing condition"
    MEDICATION = "medication", "Regular medication"
    DIETARY = "dietary", "Dietary requirement"


class AlertSeverity(models.TextChoices):
    """
    How bad it could get.

    Legacy had `status varchar(200)` — free text with no defined meaning — so
    nothing could sort, filter or escalate on it.
    """

    LOW = "low", "Low"
    MODERATE = "moderate", "Moderate"
    SEVERE = "severe", "Severe"
    LIFE_THREATENING = "life_threatening", "Life-threatening"


#: Severities a class teacher is shown without being given the clinical record.
STAFF_VISIBLE_SEVERITIES = (AlertSeverity.SEVERE, AlertSeverity.LIFE_THREATENING)


class MedicalAlert(SoftDeleteModel):
    """
    ★ The safety-critical layer: what to watch for and what to do about it.

    This exists so a class teacher can be told "carries an adrenaline pen"
    without being handed the child's consultation history. Legacy had one
    undifferentiated `medical_details` row behind one borrowed permission, so the
    only choices were everything or nothing.

    Soft-deleted: an alert that was withdrawn is a thing that happened.
    """

    learner = models.ForeignKey(
        "learners.Learner", on_delete=models.PROTECT, related_name="medical_alerts"
    )
    kind = models.CharField(max_length=16, choices=AlertKind.choices)
    #: Set when the alert is an allergy, so it points at the register rather than
    #: repeating the word. Legacy's `allergy varchar(200)` was typed by hand.
    allergy_type = models.ForeignKey(
        AllergyType,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="alerts",
    )
    summary = models.CharField(
        max_length=200, help_text="What staff need to know, in one line."
    )
    severity = models.CharField(
        max_length=20, choices=AlertSeverity.choices, default=AlertSeverity.MODERATE
    )
    #: What to actually do. An alert nobody can act on is not an alert.
    action_required = models.CharField(max_length=400, blank=True)
    #: Where the medication is kept, if there is any.
    medication_location = models.CharField(max_length=200, blank=True)
    starts_on = models.DateField(null=True, blank=True)
    #: An alert can expire — a temporary condition, a cast that comes off.
    ends_on = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("learner__last_name", "-severity")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_on__isnull=True)
                | models.Q(starts_on__isnull=True)
                | models.Q(ends_on__gte=models.F("starts_on")),
                name="alert_end_not_before_start",
            ),
            # An allergy alert names the allergy it is about.
            models.CheckConstraint(
                condition=~models.Q(kind=AlertKind.ALLERGY)
                | models.Q(allergy_type__isnull=False),
                name="allergy_alert_has_a_type",
            ),
        ]
        indexes = [models.Index(fields=("learner", "is_active"))]

    def __str__(self):
        return f"{self.learner_id}: {self.summary}"

    @property
    def is_staff_visible(self):
        """Whether this reaches a class teacher's alert list."""
        return self.is_active and self.severity in STAFF_VISIBLE_SEVERITIES


class MedicalRecord(SoftDeleteModel):
    """
    A consultation or a clinical note — the detail behind an alert.

    ★ Legacy's `medical_details` held the learner, the doctor and the allergy as
    three `varchar(200)` strings, with `period` and `status` as undefined free
    text and **no timestamps of any kind**. Every field here is typed, and every
    read is logged.
    """

    learner = models.ForeignKey(
        "learners.Learner", on_delete=models.PROTECT, related_name="medical_records"
    )
    #: A real key. Legacy typed the doctor's name into a varchar each time.
    practitioner = models.ForeignKey(
        MedicalPractitioner,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="records",
    )
    #: Set when this record is the clinical detail behind a standing alert.
    alert = models.ForeignKey(
        MedicalAlert,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="records",
    )
    recorded_on = models.DateField(db_index=True)
    condition = models.CharField(max_length=200)
    #: Legacy's `period varchar(200)` — how long the learner has had it.
    duration = models.CharField(max_length=100, blank=True)
    symptoms = models.TextField(blank=True)
    treatment = models.TextField(blank=True)
    outcome = models.CharField(max_length=400, blank=True)
    follow_up_on = models.DateField(null=True, blank=True)
    #: Who reported it — the parent, the learner, a member of staff.
    reported_by = models.CharField(max_length=150, blank=True)

    class Meta:
        ordering = ("-recorded_on", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(follow_up_on__isnull=True)
                | models.Q(follow_up_on__gte=models.F("recorded_on")),
                name="follow_up_not_before_record",
            )
        ]
        indexes = [models.Index(fields=("learner", "recorded_on"))]

    def __str__(self):
        return f"{self.learner_id}: {self.condition} ({self.recorded_on})"


class AccessAction(models.TextChoices):
    VIEW_RECORD = "view_record", "Viewed a record"
    LIST_RECORDS = "list_records", "Listed a learner's records"
    EXPORT = "export", "Exported records"
    #: An edit returns the whole record, so it is a read as well as a write.
    EDIT_RECORD = "edit_record", "Edited a record"


class MedicalAccessLog(models.Model):
    """
    ★ Who looked at a health record, and when.

    Legacy kept **no audit trail at all** on this data — not who wrote a row,
    not who read one, not even when it was created, since `date_captured` was a
    hand-formatted string that overflowed its own column.

    Append-only: rows are written by the service and never updated or deleted.
    """

    user = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="medical_accesses",
    )
    learner = models.ForeignKey(
        "learners.Learner", on_delete=models.PROTECT, related_name="medical_accesses"
    )
    action = models.CharField(max_length=20, choices=AccessAction.choices)
    record = models.ForeignKey(
        MedicalRecord,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="accesses",
    )
    accessed_at = models.DateTimeField(auto_now_add=True, db_index=True)
    #: Kept short and non-identifying beyond what is needed to trace a session.
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ("-accessed_at",)
        indexes = [
            models.Index(fields=("learner", "-accessed_at")),
            models.Index(fields=("user", "-accessed_at")),
        ]

    def __str__(self):
        return f"{self.user_id} {self.action} {self.learner_id}"
