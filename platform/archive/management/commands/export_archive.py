from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from archive.services import export


class Command(BaseCommand):
    help = "Export the declaration and journal hashes to the public Git archive."

    def add_arguments(self, parser):
        parser.add_argument("--path", default=settings.ARCHIVE_PATH)

    def handle(self, *args, **options):
        if not options["path"]:
            raise CommandError("No archive path: pass --path or set ARCHIVE_PATH.")
        commit = export(Path(options["path"]))
        self.stdout.write(commit or "Archive already up to date.")
