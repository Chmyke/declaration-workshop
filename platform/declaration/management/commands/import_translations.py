from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from declaration.translations import TranslationImportError, import_translations


class Command(BaseCommand):
    help = (
        "Import unofficial translations of the declaration from <dir>/<language code>/"
        "<article key>.v<version number>.md (title on the first line as '# Title'). "
        "All or nothing; files already imported are skipped."
    )

    def add_arguments(self, parser):
        parser.add_argument("directory", type=Path)

    def handle(self, *args, directory, **options):
        try:
            created = import_translations(directory)
        except TranslationImportError as error:
            raise CommandError(
                "Nothing imported:\n" + "\n".join(f"  {p}" for p in error.problems)
            ) from error
        self.stdout.write(f"{len(created)} translation(s) imported.")
