"""Unofficial translations of the declaration text: importing the files produced outside the
platform, and choosing what a reader sees of each article (only English is authoritative).

Import layout: `<root>/<language code>/<article key>.v<version number>.md`, the language code
as in `workshop.languages` (e.g. `zh-hans`), the title on the first line as `# Title`, the
Markdown body after it. Files other than `.md` are ignored."""

import re
from dataclasses import dataclass
from pathlib import Path

from django.db import transaction
from journal.services import record
from workshop import languages

from .models import ArticleTranslation, ArticleVersion

FILE_NAME = re.compile(r"^(?P<key>[-a-zA-Z0-9_]+)\.v(?P<number>[1-9][0-9]*)\.md$")
TITLE_LINE = re.compile(r"^#\s+(?P<title>\S.*?)\s*$")
TITLE_MAX = ArticleTranslation._meta.get_field("title").max_length


class TranslationImportError(Exception):
    """The import was refused; nothing was imported. `problems` says why, one per file."""

    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class TranslationFile:
    path: Path
    language: str
    key: str
    number: int
    title: str
    body: str


def _parse(path: Path, language: str) -> TranslationFile | str:
    """The translation in `path`, or the problem that prevents reading it."""
    name = FILE_NAME.match(path.name)
    if name is None:
        return f"{path}: the name must be <article key>.v<version number>.md"
    lines = path.read_text(encoding="utf-8-sig").strip().splitlines()
    title = TITLE_LINE.match(lines[0]) if lines else None
    if title is None:
        return f"{path}: the first line must be the title, as '# Title'"
    if len(title["title"]) > TITLE_MAX:
        return f"{path}: the title is longer than {TITLE_MAX} characters"
    body = "\n".join(lines[1:]).strip()
    if not body:
        return f"{path}: the body is empty"
    return TranslationFile(path, language, name["key"], int(name["number"]), title["title"], body)


def read_translation_files(root: Path) -> tuple[list[TranslationFile], list[str]]:
    """Every translation file under `root`, and the problems found while reading them."""
    if not root.is_dir():
        return [], [f"{root}: not a directory"]
    files, problems = [], []
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        if folder.name == languages.SOURCE_LANGUAGE:
            problems.append(f"{folder}: English is the official text, not a translation")
            continue
        if folder.name not in languages.BY_CODE:
            codes = ", ".join(
                code for code in languages.BY_CODE if code != languages.SOURCE_LANGUAGE
            )
            problems.append(f"{folder}: unknown language code (expected one of {codes})")
            continue
        for path in sorted(folder.glob("*.md")):
            parsed = _parse(path, folder.name)
            if isinstance(parsed, str):
                problems.append(parsed)
            else:
                files.append(parsed)
    return files, problems


def import_translations(root: Path) -> list[ArticleTranslation]:
    """Import the translations under `root` that are not stored yet, journaling each one.

    All or nothing: an unreadable file, an unknown article version, or a file that differs
    from the translation already stored for its version and language (stored translations
    are never overwritten) refuses the whole import. Importing the same files again creates
    nothing. Imported translations are machine-made: `reviewed` stays False."""
    files, problems = read_translation_files(root)
    versions = {
        (version.article.key, version.number): version
        for version in ArticleVersion.objects.select_related("article").filter(
            article__key__in={file.key for file in files}
        )
    }
    to_create = []
    for file in files:
        version = versions.get((file.key, file.number))
        if version is None:
            problems.append(f"{file.path}: article {file.key} has no version {file.number}")
            continue
        stored = ArticleTranslation.objects.filter(
            version=version, language=file.language, reviewed=False
        ).first()
        if stored is None:
            to_create.append((version, file))
        elif (stored.title, stored.body) != (file.title, file.body):
            problems.append(
                f"{file.path}: differs from the translation already imported for this version; "
                "translations are never overwritten"
            )
    if problems:
        raise TranslationImportError(problems)
    created = []
    with transaction.atomic():
        for version, file in to_create:
            created.append(
                ArticleTranslation.objects.create(
                    version=version, language=file.language, title=file.title, body=file.body
                )
            )
            record(
                "declaration.translation_imported",
                None,
                {"article": file.key, "version": file.number, "language": file.language},
            )
    return created


@dataclass(frozen=True)
class Reading:
    """What a reader sees of one article version: its English text, or an unofficial
    translation of it (or of an earlier version, then outdated)."""

    version: ArticleVersion
    translation: ArticleTranslation | None = None

    @property
    def title(self) -> str:
        return (self.translation or self.version).title

    @property
    def body(self) -> str:
        return (self.translation or self.version).body

    @property
    def language(self) -> languages.Language:
        code = self.translation.language if self.translation else languages.SOURCE_LANGUAGE
        return languages.get(code)

    @property
    def outdated(self) -> bool:
        """The translation is of an earlier version: the article has changed since."""
        return self.translation is not None and self.translation.version_id != self.version.pk


def readings(versions: list[ArticleVersion], language: str) -> list[Reading]:
    """How each version reads in the interface `language`: the translation of the latest
    translated version up to it (a speaker-reviewed one first), else English. A removed
    article and the English interface always read in English."""
    if language == languages.SOURCE_LANGUAGE or language not in languages.BY_CODE:
        return [Reading(version) for version in versions]
    shown = [version for version in versions if not version.is_deleted]
    best: dict[int, ArticleTranslation] = {}
    candidates = ArticleTranslation.objects.filter(
        language=language, version__article__in={version.article_id for version in shown}
    ).select_related("version")
    limits = {version.article_id: version.number for version in shown}
    for translation in candidates:
        article = translation.version.article_id
        if translation.version.number > limits[article]:
            continue
        rank = (translation.version.number, translation.reviewed)
        current = best.get(article)
        if current is None or rank > (current.version.number, current.reviewed):
            best[article] = translation
    return [
        Reading(version, None if version.is_deleted else best.get(version.article_id))
        for version in versions
    ]
