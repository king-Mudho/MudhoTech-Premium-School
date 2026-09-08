"""
    manage.py parity_report --dump "path/to/melsoftzimco_mksec.sql"

Compares the legacy source against what the migration put in the database, and
classifies every difference. Exits non-zero if anything is unexplained.

Read-only: it reads the dump and the migrated rows and writes nothing.
"""

from __future__ import annotations

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.legacy.models import MigrationRun, RunState
from apps.legacy.parity import compare as parity
from apps.legacy.parity.register import BY_CODE
from apps.legacy.sources import SqlDumpSource
from apps.legacy.sqldump import DumpFormatError


class Command(BaseCommand):
    help = "Compare a legacy dump against the migrated database."

    def add_arguments(self, parser):
        parser.add_argument("--dump", type=Path, required=True)
        parser.add_argument(
            "--run",
            type=int,
            help=(
                "The MigrationRun to check. Defaults to the latest applied run "
                "for this source."
            ),
        )
        parser.add_argument("--json", type=Path, help="Also write the report here.")
        parser.add_argument(
            "--show",
            type=int,
            default=20,
            metavar="N",
            help="How many comparisons to list per verdict (default 20).",
        )

    def handle(self, *args, **options):
        dump = options["dump"]
        if not dump.exists():
            raise CommandError(f"No such file: {dump}")

        try:
            source = SqlDumpSource(dump)
        except DumpFormatError as exc:
            raise CommandError(str(exc)) from exc

        run = self._run_for(source, options.get("run"))

        self.stdout.write(
            f"Source : {source.label}\n"
            f"SHA-256: {source.fingerprint}\n"
            f"Run    : #{run.pk} — {run.note or run.get_state_display()}\n"
        )

        report = parity.compare(source, run=run)
        self._report(report, options["show"])

        if options["json"]:
            options["json"].write_text(
                json.dumps(_as_dict(report), indent=2, default=str), encoding="utf-8"
            )
            self.stdout.write(f"\nWritten to {options['json']}")

        if not report.passed:
            raise CommandError(
                f"{len(report.unexplained)} differences are unexplained. "
                f"Every one is either a migration defect or a decision nobody "
                f"has written down."
            )

    def _run_for(self, source, run_id):
        if run_id:
            try:
                return MigrationRun.objects.get(pk=run_id)
            except MigrationRun.DoesNotExist as exc:
                raise CommandError(f"No migration run #{run_id}.") from exc

        run = (
            MigrationRun.objects.filter(
                source_fingerprint=source.fingerprint,
                dry_run=False,
                state=RunState.COMPLETED,
            )
            .order_by("-started_at")
            .first()
        )
        if run is None:
            raise CommandError(
                "This source has never been migrated for real. Run "
                "`migrate_legacy --dump ... --apply` first, or name a run with "
                "--run."
            )
        return run

    # ------------------------------------------------------------------ output

    def _report(self, report, show):
        self.stdout.write(self.style.MIGRATE_HEADING("Verdicts"))
        self.stdout.write(f"  match       {report.matched:>5}")
        self.stdout.write(f"  explained   {report.explained:>5}")
        self.stdout.write(f"  unexplained {len(report.unexplained):>5}")

        counts = report.by_divergence()
        if counts:
            self.stdout.write(self.style.MIGRATE_HEADING("\nExplained by"))
            for code, count in sorted(counts.items(), key=lambda kv: -kv[1]):
                entry = BY_CODE.get(code)
                self.stdout.write(f"  {count:>5}  {code}")
                if entry:
                    self.stdout.write(f"  {'':5}  {entry.rule} — {entry.visible_effect}")

        if report.unexplained:
            self.stdout.write(self.style.ERROR("\nUnexplained"))
            for comparison in report.unexplained[:show]:
                self.stdout.write(
                    f"  {comparison.figure}/{comparison.subject}: "
                    f"legacy {comparison.legacy_value} vs "
                    f"rebuilt {comparison.rebuilt_value}"
                )
                if comparison.note:
                    self.stdout.write(f"      {comparison.note}")
        else:
            self.stdout.write(
                self.style.SUCCESS(
                    "\nEvery difference is accounted for. Parity does not mean "
                    "the numbers match — it means nothing changed that nobody "
                    "decided."
                )
            )


def _as_dict(report):
    return {
        "source": report.source_label,
        "fingerprint": report.source_fingerprint,
        "matched": report.matched,
        "explained": report.explained,
        "unexplained": len(report.unexplained),
        "by_divergence": report.by_divergence(),
        "comparisons": [
            {
                "figure": c.figure,
                "subject": c.subject,
                "legacy": c.legacy_value,
                "rebuilt": c.rebuilt_value,
                "verdict": c.verdict,
                "divergence": c.divergence,
                "note": c.note,
            }
            for c in report.comparisons
        ],
    }
