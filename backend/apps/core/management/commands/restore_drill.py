"""
    manage.py restore_drill --archive /var/backups/school/latest.dump --into school_drill

Restores an existing backup into a scratch database and checks it.

Meant to run on a schedule, against the newest backup, whether or not anybody is
watching. The legacy repository holds nine backup files accumulated over four
years; not one of them is the production database, and nobody found out until
somebody tried to read one. A drill nobody runs is the same as no backup.
"""

from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.core import backup as backup_service


class Command(BaseCommand):
    help = "Restore a backup into a scratch database and verify it."

    def add_arguments(self, parser):
        parser.add_argument(
            "--archive",
            type=Path,
            help="The .dump to test. Omit with --from to take the newest there.",
        )
        parser.add_argument(
            "--from",
            dest="directory",
            type=Path,
            help="Directory of backups; the newest is tested.",
        )
        parser.add_argument(
            "--into",
            required=True,
            metavar="DATABASE",
            help=(
                "New scratch database name. It must not already exist; the drill "
                "creates and normally drops it. The live database is refused."
            ),
        )
        parser.add_argument(
            "--keep-scratch",
            action="store_true",
            help="Leave the restored database behind so it can be inspected.",
        )

    def handle(self, *args, **options):
        archive = options["archive"] or self._newest(options["directory"])

        self.stdout.write(f"Archive: {archive}\nInto   : {options['into']}\n")

        try:
            outcome = backup_service.verify(
                archive,
                scratch_database=options["into"],
                drop_after=not options["keep_scratch"],
            )
        except backup_service.BackupError as exc:
            raise CommandError(exc.message) from exc

        manifest = outcome["manifest"]
        self.stdout.write(
            f"Taken  : {manifest['created_at']}\n"
            f"Rows   : {sum(manifest['control_counts'].values())} across "
            f"{len(manifest['control_counts'])} control tables"
        )

        if outcome["passed"]:
            self.stdout.write(
                self.style.SUCCESS(
                    "\nRestored and checked. Row counts, money totals and the "
                    "ledger identity all match what was taken."
                )
            )
            if options["keep_scratch"]:
                self.stdout.write(
                    f"Scratch database {options['into']} left in place. Drop it "
                    f"when you are done — it holds real learner data."
                )
            return

        self.stdout.write(self.style.ERROR("\nThe restore does not match:"))
        for finding in outcome["findings"]:
            self.stdout.write(self.style.ERROR(f"  {finding}"))
        raise CommandError(
            "This backup is not a restore point. Find out why before the next "
            "one is taken on top of it."
        )

    def _newest(self, directory):
        if directory is None:
            raise CommandError("Give either --archive or --from.")
        archives = sorted(
            Path(directory).glob("*.dump"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not archives:
            raise CommandError(f"No .dump files in {directory}.")
        return archives[0]
