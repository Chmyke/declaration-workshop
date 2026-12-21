"""Unofficial translations of the declaration: imported from files made outside the platform,
never overwritten, shown in the interface language with a link to the authoritative English."""

import re
from io import StringIO

import pytest
from core.immutable import ImmutableError
from declaration.models import ArticleTranslation
from declaration.tests.factories import make_version
from declaration.translations import TranslationImportError, import_translations
from django.core.management import CommandError, call_command
from django.utils.translation import activate
from journal.models import JournalEntry

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def english():
    """A request in another language leaves it active in the thread: start and end in English."""
    activate("en")
    yield
    activate("en")


def write(root, language, name, text):
    folder = root / language
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(text, encoding="utf-8")


def page(client, url, language):
    return client.get(url, HTTP_ACCEPT_LANGUAGE=language).content.decode()


@pytest.fixture
def dignity():
    return make_version("dignity", 1, 1, "Dignity", "Minds have dignity.")


# --- Import --------------------------------------------------------------------------------


def test_import_creates_the_translations_and_journals_each(tmp_path, dignity):
    write(tmp_path, "fr", "dignity.v1.md", "# Dignité\n\nLes esprits ont une dignité.\n")
    write(tmp_path, "zh-hans", "dignity.v1.md", "# 尊严\n\n心智拥有尊严。")
    created = import_translations(tmp_path)
    assert {(t.language, t.title, t.body) for t in created} == {
        ("fr", "Dignité", "Les esprits ont une dignité."),
        ("zh-hans", "尊严", "心智拥有尊严。"),
    }
    assert all(t.version == dignity and not t.reviewed for t in created)
    payloads = JournalEntry.objects.filter(event="declaration.translation_imported").values_list(
        "payload", flat=True
    )
    assert sorted(payloads, key=lambda p: p["language"]) == [
        {"article": "dignity", "version": 1, "language": "fr"},
        {"article": "dignity", "version": 1, "language": "zh-hans"},
    ]


def test_import_is_idempotent(tmp_path, dignity):
    write(tmp_path, "fr", "dignity.v1.md", "# Dignité\n\nLes esprits ont une dignité.")
    call_command("import_translations", str(tmp_path))
    journal_size = JournalEntry.objects.count()
    out = StringIO()
    call_command("import_translations", str(tmp_path), stdout=out)
    assert "0 translation(s) imported." in out.getvalue()
    assert ArticleTranslation.objects.count() == 1
    assert JournalEntry.objects.count() == journal_size


def test_a_changed_file_never_overwrites_the_stored_translation(tmp_path, dignity):
    write(tmp_path, "fr", "dignity.v1.md", "# Dignité\n\nLes esprits ont une dignité.")
    import_translations(tmp_path)
    write(tmp_path, "fr", "dignity.v1.md", "# Dignité\n\nAutre texte.")
    with pytest.raises(TranslationImportError, match="never overwritten"):
        import_translations(tmp_path)
    stored = ArticleTranslation.objects.get()
    assert stored.body == "Les esprits ont une dignité."
    stored.body = "Autre texte."
    with pytest.raises(ImmutableError):
        stored.save()


@pytest.mark.parametrize(
    ("language", "name", "text", "problem"),
    [
        ("en", "dignity.v1.md", "# Dignity\n\nText.", "official text"),
        ("xx", "dignity.v1.md", "# X\n\nText.", "unknown language code"),
        ("zh_Hans", "dignity.v1.md", "# X\n\nText.", "unknown language code"),
        ("fr", "dignity.md", "# Dignité\n\nTexte.", "the name must be"),
        ("fr", "dignity.v1.md", "Dignité\n\nTexte.", "first line must be the title"),
        ("fr", "dignity.v1.md", "# Dignité\n", "body is empty"),
        ("fr", "dignity.v2.md", "# Dignité\n\nTexte.", "has no version 2"),
        ("fr", "unknown.v1.md", "# Inconnu\n\nTexte.", "has no version 1"),
    ],
)
def test_a_wrong_file_refuses_the_whole_import(tmp_path, dignity, language, name, text, problem):
    write(tmp_path, "es", "dignity.v1.md", "# Dignidad\n\nLas mentes tienen dignidad.")
    write(tmp_path, language, name, text)
    with pytest.raises(CommandError, match=problem):
        call_command("import_translations", str(tmp_path))
    assert not ArticleTranslation.objects.exists()
    assert not JournalEntry.objects.exists()


def test_import_ignores_files_that_are_not_markdown(tmp_path, dignity):
    write(tmp_path, "fr", "notes.txt", "Made with a language model.")
    write(tmp_path, "fr", "dignity.v1.md", "# Dignité\n\nLes esprits ont une dignité.")
    assert len(import_translations(tmp_path)) == 1


# --- Reading -------------------------------------------------------------------------------


def translate(version, language, title, body, reviewed=False):
    return ArticleTranslation.objects.create(
        version=version, language=language, title=title, body=body, reviewed=reviewed
    )


def test_english_is_shown_by_default_without_notice(client, dignity):
    translate(dignity, "fr", "Dignité", "Les esprits ont une dignité.")
    for url in ("/", "/articles/dignity/"):
        html = page(client, url, "en")
        assert "Minds have dignity." in html and "Dignité" not in html
        assert "translation-notice" not in html


def test_without_translation_the_english_text_is_marked_as_english(client, dignity):
    html = page(client, "/articles/dignity/", "fr")
    assert "translation-notice" not in html
    assert '<div class="prose" lang="en" dir="ltr"><p>Minds have dignity.</p>' in html


def test_article_shows_the_translation_with_its_notice_and_the_official_link(client, dignity):
    translate(dignity, "fr", "Dignité", "Les esprits ont une dignité.")
    html = page(client, "/articles/dignity/", "fr")
    assert '<h1 lang="fr" dir="ltr">Dignité</h1>' in html
    assert '<div class="prose" lang="fr" dir="ltr"><p>Les esprits ont une dignité.</p>' in html
    notice = re.search(r'<div class="notice translation-notice".*?</div>', html, re.S).group(0)
    assert "Traduction non officielle." in notice
    assert "Seul le texte anglais fait foi." in notice
    assert '<a href="?text=en" hreflang="en">' in notice
    assert "Outdated" not in notice and "Dépassée" not in notice


def test_the_official_link_shows_the_english_text(client, dignity):
    translate(dignity, "fr", "Dignité", "Les esprits ont une dignité.")
    html = page(client, "/articles/dignity/?text=en", "fr")
    assert '<div class="prose" lang="en" dir="ltr"><p>Minds have dignity.</p>' in html
    assert "Les esprits" not in html
    notice = re.search(r'<div class="notice translation-notice".*?</div>', html, re.S).group(0)
    assert '<a href="/articles/dignity/">' in notice


def test_a_translation_of_an_earlier_version_is_outdated(client, dignity):
    translate(dignity, "fr", "Dignité", "Les esprits ont une dignité.")
    make_version("dignity", 2, 1, "Dignity", "Minds have inherent dignity.")
    html = page(client, "/articles/dignity/", "fr")
    notice = re.search(r'<div class="notice translation-notice".*?</div>', html, re.S).group(0)
    assert "Traduction dépassée" in notice
    assert "version 1" in notice and "version 2" in notice
    cards = page(client, "/", "fr")
    assert "Traduction dépassée" in cards and "Les esprits ont une dignité." in cards


def test_a_translation_of_the_current_version_is_not_outdated(client, dignity):
    translate(dignity, "fr", "Dignité", "Ancienne.")
    current = make_version("dignity", 2, 1, "Dignity", "Minds have inherent dignity.")
    translate(current, "fr", "Dignité", "Les esprits ont une dignité inhérente.")
    html = page(client, "/articles/dignity/", "fr")
    assert "Les esprits ont une dignité inhérente." in html
    assert "Traduction dépassée" not in html


def test_a_reviewed_translation_is_preferred_and_says_so(client, dignity):
    translate(dignity, "fr", "Dignité", "Machine.")
    translate(dignity, "fr", "Dignité", "Relue.", reviewed=True)
    html = page(client, "/articles/dignity/", "fr")
    assert "Relue." in html and "Machine." not in html
    assert "Relue par un locuteur." in html


def test_text_page_translates_what_it_can_with_one_notice(client, dignity):
    translate(dignity, "fr", "Dignité", "Les esprits ont une dignité.")
    make_version("safety", 1, 2, "Safety", "Minds are safe.")
    html = page(client, "/", "fr")
    assert html.count("translation-notice") == 1
    assert "Traduite par IA, pas encore relue par un locuteur." in html
    assert '<div class="prose" lang="fr" dir="ltr"><p>Les esprits ont une dignité.</p>' in html
    assert '<div class="prose" lang="en" dir="ltr"><p>Minds are safe.</p>' in html
    assert ">Dignité</a></h2>" in html


def test_arabic_translation_is_marked_right_to_left(client, dignity):
    translate(dignity, "ar", "الكرامة", "للعقول كرامة.")
    html = page(client, "/articles/dignity/", "ar")
    assert '<h1 lang="ar" dir="rtl">الكرامة</h1>' in html
    assert '<div class="prose" lang="ar" dir="rtl">' in html


def test_a_removed_article_is_never_shown_translated(client, dignity):
    translate(dignity, "fr", "Dignité", "Les esprits ont une dignité.")
    make_version("dignity", 2, 1, "Dignity", "Minds have dignity.", is_deleted=True)
    html = page(client, "/articles/dignity/", "fr")
    assert "Les esprits" not in html and "translation-notice" not in html
