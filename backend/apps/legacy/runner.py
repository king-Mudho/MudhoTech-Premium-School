"""
Running a migration.

The whole run is one transaction. Either every loader lands or none does — a
half-migrated school, with learners but no fees, is worse than an empty one
because it looks finished.

A dry run does exactly the same work and then rolls back, which is the only way
to find out what a migration will do to real data. It is the default.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.db import transaction
from django.utils import timezone

from .context import MigrationContext
from .models import MigrationRun, RunState, Severity
from .registry import resolve_order


class DryRunRollback(Exception):
    """Raised at the end of a dry run to undo everything it did."""


@dataclass
class RunResult:
    run: MigrationRun
    outcomes: dict
    issue_codes: dict
    issue_places: dict
    blockers: int
    defects: int
    notices: int
    loaders: list[str]
    dry_run: bool

    @property
    def total_records(self) -> int:
        return sum(self.outcomes.values())


def migrate(
    source,
    *,
    only: list[str] | None = None,
    dry_run: bool = True,
    started_by=None,
    verbose: bool = False,
) -> RunResult:
    """
    Migrate one legacy source into the rebuilt schema.

    `only` names loaders to run; their dependencies are pulled in automatically,
    because running `billing` without `people` would attach every invoice to
    nothing and record it as a success.
    """
    loaders = resolve_order(only)
    names = [loader.name for loader in loaders]

    run = MigrationRun.objects.create(
        source_label=source.label,
        source_fingerprint=source.fingerprint,
        dry_run=dry_run,
        loaders=",".join(names)[:500],
        started_by=started_by,
    )
    ctx = MigrationContext(run=run, source=source, verbose=verbose)

    failure: Exception | None = None
    try:
        with transaction.atomic():
            ctx.rehydrate()
            for loader in loaders:
                loader.run(ctx)
            if dry_run:
                raise DryRunRollback
    except DryRunRollback:
        pass
    except Exception as exc:  # noqa: BLE001 — recorded, then re-raised
        failure = exc

    # The run row itself is written outside the rolled-back transaction, so a
    # dry run still leaves a record of what it found. Counters come from the
    # context rather than the database for the same reason.
    counts = _issue_counts(ctx)
    result = RunResult(
        run=run,
        outcomes=dict(ctx.outcomes),
        issue_codes=dict(ctx.issue_codes),
        issue_places=dict(ctx.issue_places),
        blockers=counts[Severity.BLOCKER],
        defects=counts[Severity.DEFECT],
        notices=counts[Severity.NOTICE],
        loaders=names,
        dry_run=dry_run,
    )

    MigrationRun.objects.filter(pk=run.pk).update(
        state=RunState.FAILED if failure else RunState.COMPLETED,
        finished_at=timezone.now(),
        note=_summary(result, failure),
    )
    run.refresh_from_db()

    if failure is not None:
        raise failure
    return result


def _issue_counts(ctx: MigrationContext) -> dict[str, int]:
    """
    Severity counts for the run, taken from the context rather than the table.

    A dry run rolls `MigrationIssue` back, and those counts are the entire point
    of a dry run — querying the table would report zero blockers on exactly the
    run whose blockers matter most.
    """
    tally = ctx.severities
    return {
        Severity.BLOCKER: tally.get(Severity.BLOCKER, 0),
        Severity.DEFECT: tally.get(Severity.DEFECT, 0),
        Severity.NOTICE: tally.get(Severity.NOTICE, 0),
    }


def _summary(result: RunResult, failure: Exception | None) -> str:
    if failure is not None:
        return f"Failed: {type(failure).__name__}: {failure}"
    parts = [
        f"{name}={count}" for name, count in sorted(result.outcomes.items())
    ]
    return (
        f"{'Dry run' if result.dry_run else 'Applied'} — "
        f"{', '.join(parts) or 'nothing'}; "
        f"{result.blockers} blockers, {result.defects} known defects."
    )
