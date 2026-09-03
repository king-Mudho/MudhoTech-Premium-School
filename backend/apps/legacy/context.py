"""
What a loader is handed.

A loader never touches `MigrationRun` or `MigratedRecord` directly. It reads
rows from the source, calls `record()` for each one, and `issue()` when the data
is wrong. The context owns the provenance, the idempotency and the id map, so
seven loaders cannot each get them subtly different.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Iterator

from django.db import models as django_models

from .coercion import Uncoercible
from .models import MigratedRecord, MigrationIssue, MigrationRun, Outcome, Severity


def label_of(model: type[django_models.Model] | django_models.Model) -> str:
    meta = model._meta
    return f"{meta.app_label}.{meta.object_name}"


@dataclass
class MigrationContext:
    """The one object a loader talks to."""

    run: MigrationRun
    source: object  # a LegacySource
    verbose: bool = False

    #: legacy table -> {legacy pk: new pk}. Loaders resolve foreign keys through
    #: this rather than by re-querying, because legacy ids are not preserved:
    #: `students.id` 1 does not become `Learner.id` 1, and pretending otherwise
    #: is how a payment ends up attached to the wrong child.
    _ids: dict[str, dict[str, int]] = field(default_factory=dict)
    _outcomes: Counter = field(default_factory=Counter)
    _issue_codes: Counter = field(default_factory=Counter)
    #: Counted here as well as written to the table, because a dry run rolls
    #: the table back and the counts are the entire point of a dry run.
    _severities: Counter = field(default_factory=Counter)
    #: (legacy table, code) -> count. What a report needs to be actionable:
    #: "351 dangling references" is noise until you know which table.
    _issue_places: Counter = field(default_factory=Counter)

    # ------------------------------------------------------------------ reading

    def rows(self, table: str) -> Iterator[dict[str, str | None]]:
        """Rows of one legacy table, or nothing if the source lacks it."""
        if table not in self.source.tables():
            self.issue(
                Severity.NOTICE,
                "table_absent",
                table,
                detail="Not present in this source; nothing to migrate.",
            )
            return iter(())
        return self.source.rows(table)

    # ------------------------------------------------------------- provenance

    def record(
        self,
        legacy_table: str,
        legacy_pk,
        target,
        outcome: str,
        message: str = "",
    ) -> None:
        """Note what one legacy row became."""
        target_model = target if isinstance(target, str) else label_of(target)
        target_pk = "" if isinstance(target, str) or target is None else str(target.pk)

        MigratedRecord.objects.update_or_create(
            source_fingerprint=self.run.source_fingerprint,
            legacy_table=legacy_table,
            legacy_pk=str(legacy_pk),
            target_model=target_model,
            defaults={
                "run": self.run,
                "target_pk": target_pk,
                "outcome": outcome,
                "message": message[:500],
            },
        )
        self._outcomes[outcome] += 1

    def already_migrated(self, legacy_table: str, legacy_pk, model) -> int | None:
        """
        The new pk for a legacy row an earlier run handled, if there is one.

        Scoped to **this source**. Without that scope, migrating a second
        school's dump finds the first school's `students#1` and skips the row —
        so the second school arrives with no learners and the run reports
        success.
        """
        existing = MigratedRecord.objects.filter(
            source_fingerprint=self.run.source_fingerprint,
            legacy_table=legacy_table,
            legacy_pk=str(legacy_pk),
            target_model=label_of(model),
        ).exclude(target_pk="").first()
        return int(existing.target_pk) if existing else None

    def issue(
        self,
        severity: str,
        code: str,
        legacy_table: str,
        legacy_pk="",
        field: str = "",
        detail: str = "",
    ) -> None:
        MigrationIssue.objects.create(
            run=self.run,
            severity=severity,
            code=code,
            legacy_table=legacy_table,
            legacy_pk=str(legacy_pk),
            field=field,
            detail=detail[:1000],
        )
        self._issue_codes[code] += 1
        self._severities[severity] += 1
        self._issue_places[(legacy_table, code)] += 1

    # ------------------------------------------------------------------ id map

    def remember(self, legacy_table: str, legacy_pk, obj) -> None:
        self._ids.setdefault(legacy_table, {})[str(legacy_pk)] = obj.pk

    def resolve(self, legacy_table: str, legacy_pk) -> int | None:
        if legacy_pk in (None, "", "0"):
            return None
        return self._ids.get(legacy_table, {}).get(str(legacy_pk))

    def rehydrate(self) -> int:
        """
        Rebuild the id map from what earlier runs recorded.

        Called once before any loader runs. Without it, `--only billing` after a
        separate `--only people` run resolves no learners at all and quietly
        skips every invoice — the failure mode this whole app exists to prevent.

        Runs of a *different* source are excluded: two schools' dumps both have
        a `students#1`, and mixing their id maps would attach one school's fees
        to the other school's children.
        """
        pairs = (
            MigratedRecord.objects.filter(
                source_fingerprint=self.run.source_fingerprint
            )
            .exclude(target_pk="")
            .values_list("legacy_table", "legacy_pk", "target_pk")
        )
        loaded = 0
        for legacy_table, legacy_pk, target_pk in pairs.iterator():
            self._ids.setdefault(legacy_table, {})[legacy_pk] = int(target_pk)
            loaded += 1
        return loaded

    # ------------------------------------------------------------------ helper

    def coerce(self, fn, value, *, table, pk, field_name, severity=Severity.NOTICE, **kw):
        """
        Run a coercion, and turn a failure into a recorded issue plus a default.

        This is the single place the "never invent a value" rule is enforced:
        when a date cannot be read, the row still migrates, the field is empty,
        and somebody can find out why.
        """
        try:
            return fn(value, **kw)
        except Uncoercible as exc:
            self.issue(
                severity,
                exc.code,
                table,
                pk,
                field_name,
                detail=f"{value!r} could not be read; left unset.",
            )
            return kw.get("default")

    # ------------------------------------------------------------------ summary

    @property
    def outcomes(self) -> Counter:
        return self._outcomes

    @property
    def issue_codes(self) -> Counter:
        return self._issue_codes

    @property
    def severities(self) -> Counter:
        return self._severities

    @property
    def issue_places(self) -> Counter:
        return self._issue_places
