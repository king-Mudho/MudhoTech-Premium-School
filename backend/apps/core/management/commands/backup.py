"""
    manage.py backup --to /var/backups/school
    manage.py backup --to /var/backups/school --keep 14 --verify-into school_drill

Takes a backup. With `--verify-into` it also restores it into a scratch database
and checks it, which is the only thing that turns a file into a restore point.
"""

from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.core import backup as backup_service


class Command(BaseCommand):
    help = "Back up the database and media, and optionally prove the backup restores."

    def add_arguments(self, parser):
        parser.add_argument(
            "--to", type=Path, required=True, help="Directory to write into."
        )
        parser.add_argument(
            "--keep",
            type=int,
            help=(
                "Delete all but the newest N backups. Omit to delete nothing — "
                "retention is a decision, so nothing is pruned unless asked."
            ),
        )
        parser.add_argument(
            "--verify-into",
            metavar="DATABASE",
            help=(
                "Restore the new backup into this scratch database and check it. "
                "The database is created and dropped by the drill; it must not "
                "be the live one."
            ),
        )
        parser.add_argument(
            "--no-media",
            action="store_true",
            help="Database only. Learner photographs and documents are then not backed up.",
        )

    def handle(self, *args, **options):
        try:
            result = backup_service.dump(
                options["to"], include_media=not options["no_media"]
            )
        except backup_service.BackupError as exc:
            raise CommandError(exc.message) from exc

        manifest = result.manifest
        self.stdout.write(
            f"Archive : {result.path}\n"
            f"Size    : {result.size / 1_048_576:.1f} MiB\n"
            f"SHA-256 : {manifest['archive_sha256']}\n"
            f"Media   : {manifest['media_archive'] or 'none — nothing in MEDIA_ROOT'}"
        )

        self.stdout.write(self.style.MIGRATE_HEADING("\nWhat it claims to hold"))
        for table, count in manifest["control_counts"].items():
            self.stdout.write(f"  {table:32s} {count:>8}")
        for key, value in manifest["money"].items():
            self.stdout.write(f"  {key:32s} {value:>8}")

        if options["keep"]:
            try:
                removed = backup_service.prune(options["to"], keep=options["keep"])
            except backup_service.BackupError as exc:
                raise CommandError(exc.message) from exc
            self.stdout.write(
                f"\nPruned {len(removed)} backup(s), keeping {options['keep']}."
            )

        if not options["verify_into"]:
            self.stdout.write(
                self.style.WARNING(
                    "\nNot verified. This is a file, not a restore point, until "
                    "it has been restored and checked — run again with "
                    "--verify-into, or `manage.py restore_drill`."
                )
            )
            return

        self._verify(result.path, options["verify_into"])

    def _verify(self, archive, scratch):
        self.stdout.write(self.style.MIGRATE_HEADING("\nRestore drill"))
        try:
            outcome = backup_service.verify(archive, scratch_database=scratch)
        except backup_service.BackupError as exc:
            raise CommandError(exc.message) from exc

        if outcome["passed"]:
            self.stdout.write(
                self.style.SUCCESS(
                    "  Restored and checked. Row counts, money totals and the "
                    "ledger identity all match the manifest."
                )
            )
            return

        for finding in outcome["findings"]:
            self.stdout.write(self.style.ERROR(f"  {finding}"))
        raise CommandError(
            "The backup did not restore correctly. Do not rely on it."
        )
