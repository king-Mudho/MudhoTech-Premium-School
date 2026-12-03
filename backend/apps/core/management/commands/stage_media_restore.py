from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from apps.core.backup import BackupError
from apps.core.media_restore import restore_to_staging


class Command(BaseCommand):
    help = "Restore backup media to a new staging directory; never overwrite live files."

    def add_arguments(self, parser):
        parser.add_argument("--manifest", required=True, type=Path)
        parser.add_argument("--into", required=True, type=Path)
        parser.add_argument("--max-bytes", type=int, default=10 * 1024**3)

    def handle(self, *args, **options):
        try:
            result = restore_to_staging(options["manifest"], options["into"], max_bytes=options["max_bytes"])
        except BackupError as exc:
            raise CommandError(exc.message) from exc
        self.stdout.write(self.style.SUCCESS(f"Staged {result['files']} files ({result['bytes']} bytes) in {result['destination']}."))
        self.stdout.write("Validate contents and permissions before any separately authorised live restore.")
