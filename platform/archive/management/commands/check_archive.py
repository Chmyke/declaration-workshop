from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from archive.services import verify_archive


class Command(BaseCommand):
    help = "Check the Git archive against the database. Exits non-zero on any discrepancy."

    def add_arguments(self, parser):
        parser.add_argument("--path", default=settings.ARCHIVE_PATH)

    def handle(self, *args, **options):
        if not options["path"]:
            raise CommandError("No archive path: pass --path or set ARCHIVE_PATH.")
        problems = verify_archive(Path(options["path"]))
        if problems:
            for problem in problems:
                self.stderr.write(problem)
            raise CommandError(f"{len(problems)} discrepancies between the database and archive.")
        self.stdout.write("Archive consistent.")
