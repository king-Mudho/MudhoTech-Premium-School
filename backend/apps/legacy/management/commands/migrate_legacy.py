"""
    manage.py migrate_legacy --dump "path/to/melsoftzimco_mksec.sql"

Dry by default. Applying anything needs `--apply`, and there is no flag that
skips the dry run — you are meant to read one first.
"""

from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.legacy.models import MigrationIssue, Severity
from apps.legacy.registry import DependencyError, all_loaders, resolve_order
from apps.legacy.runner import migrate
from apps.legacy.sources import SqlDumpSource
from apps.legacy.sqldump import DumpFormatError


class Command(BaseCommand):
    help = "Migrate a legacy MKS database dump into the rebuilt schema."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dump", type=Path, help="A `mysqldump --complete-insert` file."
        )
        parser.add_argument(
            "--only",
            action="append",
            default=[],
            metavar="LOADER",
            help="Run only this loader (repeatable). Dependencies are pulled in.",
        )
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Actually write. Without it the run is a dry run and rolls back.",
        )
        parser.add_argument(
            "--list", action="store_true", help="List the loaders and exit."
        )
        parser.add_argument(
            "--issues",
            type=int,
            default=15,
            metavar="N",
            help="How many issues to print per severity (default 15, 0 for none).",
        )

    def handle(self, *args, **options):
        if options["list"]:
            self._list_loaders()
            return

        dump = options["dump"]
        if not dump:
            raise CommandError("--dump is required (or --list).")
        if not dump.exists():
            raise CommandError(f"No such file: {dump}")

        try:
            source = SqlDumpSource(dump)
        except DumpFormatError as exc:
            raise CommandError(str(exc)) from exc

        try:
            planned = resolve_order(options["only"] or None)
        except DependencyError as exc:
            raise CommandError(str(exc)) from exc

        dry_run = not options["apply"]
        self.stdout.write(
            f"Source : {source.label}\n"
            f"SHA-256: {source.fingerprint}\n"
            f"Tables : {len(source.tables())}\n"
            f"Loaders: {', '.join(loader.name for loader in planned)}\n"
            f"Mode   : {'DRY RUN (nothing is written)' if dry_run else 'APPLY'}\n"
        )

        try:
            result = migrate(
                source,
                only=options["only"] or None,
                dry_run=dry_run,
                verbose=options["verbosity"] > 1,
            )
        except DumpFormatError as exc:
            raise CommandError(str(exc)) from exc

        self._report(result, options["issues"], dry_run)

    # ------------------------------------------------------------------ output

    def _list_loaders(self):
        for loader in resolve_order(None):
            depends = ", ".join(loader.depends_on) or "—"
            self.stdout.write(f"{loader.name:14s} after: {depends}")
            self.stdout.write(f"{'':14s} {loader.description}")
            self.stdout.write(f"{'':14s} reads: {', '.join(loader.legacy_tables)}\n")

    def _report(self, result, issue_limit, dry_run):
        self.stdout.write(self.style.MIGRATE_HEADING("\nRows"))
        for outcome, count in sorted(result.outcomes.items()):
            self.stdout.write(f"  {outcome:10s} {count:>6}")
        if not result.outcomes:
            self.stdout.write("  nothing")

        self.stdout.write(self.style.MIGRATE_HEADING("\nIssues"))
        self.stdout.write(f"  blockers {result.blockers:>6}   (rows not migrated)")
        self.stdout.write(f"  defects  {result.defects:>6}   (known legacy faults met)")
        self.stdout.write(f"  notices  {result.notices:>6}")

        if issue_limit and result.issue_places:
            # By table as well as by code. "351 dangling references" is noise
            # until you know which table they are in.
            self.stdout.write("\n  by table and code:")
            for (table, code), count in sorted(
                result.issue_places.items(), key=lambda kv: (-kv[1], kv[0])
            )[:issue_limit]:
                self.stdout.write(f"    {count:>5}  {table}.{code}")

        if not dry_run and issue_limit:
            self._print_blockers(result, issue_limit)

        if dry_run:
            self.stdout.write(
                self.style.WARNING(
                    "\nDry run — everything above was rolled back. "
                    "Re-run with --apply to write it."
                )
            )
        elif result.blockers:
            self.stdout.write(
                self.style.WARNING(
                    f"\nApplied, with {result.blockers} rows not migrated. "
                    f"Read them before cutover:\n"
                    f"  MigrationIssue.objects.filter(run_id={result.run.pk}, "
                    f"severity='blocker')"
                )
            )
        else:
            self.stdout.write(
                self.style.SUCCESS("\nApplied. No rows were left behind.")
            )

    def _print_blockers(self, result, limit):
        blockers = MigrationIssue.objects.filter(
            run=result.run, severity=Severity.BLOCKER
        )[:limit]
        if not blockers:
            return
        self.stdout.write(self.style.MIGRATE_HEADING("\nBlockers"))
        for issue in blockers:
            where = f"{issue.legacy_table}#{issue.legacy_pk}"
            self.stdout.write(f"  {where:34s} {issue.code}")
            if issue.detail:
                self.stdout.write(f"  {'':34s} {issue.detail[:120]}")
