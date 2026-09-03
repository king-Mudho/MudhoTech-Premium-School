"""
The record of what a migration run did.

A migration that leaves no trace is not verifiable. Six months after cutover,
"where did this learner come from?" and "why is this invoice 4 cents off?" are
the only questions that matter, and neither can be answered from the migrated
rows alone.

So every run writes three things: what it read (`MigrationRun`, with the
source's SHA-256), what each legacy row became (`MigratedRecord`), and every
defect it met on the way (`MigrationIssue`). The last one is the part a naive
migration skips — and then nobody can explain the diffs.
"""

from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class RunState(models.TextChoices):
    RUNNING = "running", "Running"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"


class MigrationRun(TimeStampedModel):
    """One invocation of `migrate_legacy`."""

    source_label = models.CharField(
        max_length=200, help_text="The dump filename, or the schema it came from."
    )
    source_fingerprint = models.CharField(
        max_length=64,
        db_index=True,
        help_text="SHA-256 of the source, so a run can prove what it read.",
    )
    #: A dry run resolves and validates everything, then rolls back. It is the
    #: only safe way to find out what a migration would do to real data.
    dry_run = models.BooleanField(default=True)
    loaders = models.CharField(
        max_length=500, blank=True, help_text="Which loaders ran, comma-separated."
    )
    state = models.CharField(
        max_length=16, choices=RunState.choices, default=RunState.RUNNING, db_index=True
    )
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    started_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="migration_runs",
    )
    note = models.TextField(blank=True)

    class Meta:
        ordering = ("-started_at",)

    def __str__(self):
        mode = "dry run" if self.dry_run else "live"
        return f"{self.source_label} ({mode}, {self.get_state_display().lower()})"


class Outcome(models.TextChoices):
    CREATED = "created", "Created"
    UPDATED = "updated", "Updated"
    #: Already migrated by an earlier run, and unchanged. Re-running is safe.
    UNCHANGED = "unchanged", "Unchanged"
    #: Deliberately not migrated — see the message. A skip is a decision, and
    #: it is recorded as one.
    SKIPPED = "skipped", "Skipped"
    FAILED = "failed", "Failed"


class MigratedRecord(models.Model):
    """
    One legacy row, and what became of it.

    Unique on (source, legacy_table, legacy_pk, target_model) **across runs, not
    within one** — that is what makes the migration idempotent. Re-running after
    a failure resumes rather than duplicating, which matters most for the table
    it would hurt most: payments.
    """

    run = models.ForeignKey(
        MigrationRun, on_delete=models.CASCADE, related_name="records"
    )
    #: Denormalised from the run on purpose. Two schools' dumps both contain a
    #: `students#1`, so identity is (source, table, pk) — not (table, pk). With
    #: the fingerprint out of the key, migrating a second school silently
    #: skipped every row whose id the first school had already used.
    source_fingerprint = models.CharField(max_length=64, db_index=True)
    legacy_table = models.CharField(max_length=100, db_index=True)
    legacy_pk = models.CharField(max_length=64)
    target_model = models.CharField(
        max_length=100, help_text='App-labelled, e.g. "learners.Learner".'
    )
    target_pk = models.CharField(max_length=64, blank=True)
    outcome = models.CharField(max_length=16, choices=Outcome.choices, db_index=True)
    message = models.CharField(max_length=500, blank=True)
    migrated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("legacy_table", "legacy_pk")
        constraints = [
            models.UniqueConstraint(
                fields=(
                    "source_fingerprint",
                    "legacy_table",
                    "legacy_pk",
                    "target_model",
                ),
                name="uniq_legacy_row_per_target",
            )
        ]
        indexes = [models.Index(fields=("target_model", "target_pk"))]

    def __str__(self):
        return f"{self.legacy_table}#{self.legacy_pk} -> {self.target_model}#{self.target_pk}"


class Severity(models.TextChoices):
    #: Migrated, but something was lost or assumed. Read these before cutover.
    NOTICE = "notice", "Notice"
    #: A known legacy defect met in the data. Expected, and named.
    DEFECT = "defect", "Known legacy defect"
    #: The row could not be migrated. This is the list that has to reach zero.
    BLOCKER = "blocker", "Blocker"


class MigrationIssue(TimeStampedModel):
    """
    Something the run met that a human needs to know about.

    Blueprint §13 asks for figures known to be wrong to be captured so a later
    divergence is *explained* rather than discovered. This is where that lands
    at row level: `unif_stock_mgnt` going negative, a `0000-00-00` date of
    birth, a payment whose invoice no longer exists.
    """

    run = models.ForeignKey(
        MigrationRun, on_delete=models.CASCADE, related_name="issues"
    )
    severity = models.CharField(
        max_length=16, choices=Severity.choices, default=Severity.NOTICE, db_index=True
    )
    code = models.CharField(
        max_length=64, db_index=True, help_text='Machine-readable, e.g. "unreadable_date".'
    )
    legacy_table = models.CharField(max_length=100, db_index=True)
    legacy_pk = models.CharField(max_length=64, blank=True)
    field = models.CharField(max_length=100, blank=True)
    detail = models.CharField(max_length=1000, blank=True)

    class Meta:
        ordering = ("severity", "legacy_table", "legacy_pk")
        indexes = [models.Index(fields=("run", "severity"))]

    def __str__(self):
        where = f"{self.legacy_table}#{self.legacy_pk}" if self.legacy_pk else self.legacy_table
        return f"[{self.severity}] {self.code} at {where}"
