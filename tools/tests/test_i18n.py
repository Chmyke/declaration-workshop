import gettext
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import i18n  # noqa: E402
from workshop.languages import LANGUAGES  # noqa: E402

PLATFORM = i18n.PLATFORM
LOCALE = i18n.LOCALE
CODES = [language.code for language in LANGUAGES]


def test_no_missing_translation():
    assert i18n.missing(PLATFORM, LOCALE) == {code: set() for code in CODES if code != "en"}


def test_mo_files_match_po(tmp_path):
    for code in CODES:
        po = i18n.po_path(LOCALE, code)
        i18n.write_mo(i18n.read_po(po), tmp_path / "x.mo")
        assert (tmp_path / "x.mo").read_bytes() == po.with_suffix(".mo").read_bytes()


def test_simplified_chinese_uses_django_locale_directory():
    assert i18n.po_path(LOCALE, "zh-hans").parts[-3] == "zh_Hans"


def test_check_passes_on_committed_catalogs():
    assert i18n.problems() == []


def test_extract_template_tags():
    text = (
        "{% trans \"Sign in\" %}{% translate 'Main' as label %}"
        "{% blocktrans with pk=x.pk %}Review {{ pk }} at 100%{% endblocktrans %}"
        "{% blocktrans count counter=n %}{{ counter }} vote{% plural %}{{ counter }} votes"
        "{% endblocktrans %}"
        "{% blocktrans trimmed %}\n  Two\n  lines\n{% endblocktrans %}"
    )
    assert i18n.extract_template(text) == {
        "Sign in",
        "Main",
        "Review %(pk)s at 100%%",
        "%(counter)s vote\0%(counter)s votes",
        "Two lines",
    }


def test_extract_python_calls():
    text = (
        "from django.utils.translation import gettext as _\n"
        "a = _('One')\nb = gettext_lazy(\"Two\")\nc = translation.gettext('Three')\n"
        "d = _(name)\ne = other('Four')\n"
    )
    assert i18n.extract_python(text) == {"One", "Two", "Three"}


def test_po_round_trip_with_plural_and_escapes(tmp_path):
    catalog = {
        "": "Language: fr\nPlural-Forms: nplurals=2; plural=(n > 1);\n",
        'Say "hi"\\': "Dis « salut »\\",
        "%(n)s vote\0%(n)s votes": "%(n)s voix\0%(n)s voix",
    }
    path = tmp_path / "django.po"
    i18n.write_po(catalog, path)
    assert i18n.read_po(path) == catalog


def test_mo_is_readable_by_gettext(tmp_path):
    catalog = {
        "": "Content-Type: text/plain; charset=UTF-8\nPlural-Forms: nplurals=2; plural=(n > 1);\n",
        "Sign in": "Se connecter",
        "Untranslated": "",
        "%(n)s vote\0%(n)s votes": "%(n)s voix\0%(n)s voix au pluriel",
    }
    path = tmp_path / "django.mo"
    i18n.write_mo(catalog, path)
    with path.open("rb") as handle:
        translations = gettext.GNUTranslations(handle)
    assert translations.gettext("Sign in") == "Se connecter"
    assert translations.gettext("Untranslated") == "Untranslated"
    assert translations.ngettext("%(n)s vote", "%(n)s votes", 1) == "%(n)s voix"
    assert translations.ngettext("%(n)s vote", "%(n)s votes", 2) == "%(n)s voix au pluriel"


def test_missing_reports_untranslated_strings(tmp_path):
    (tmp_path / "page.html").write_text('{% trans "Hello" %}', encoding="utf-8")
    locale = tmp_path / "locale"
    for code in CODES:
        catalog = i18n.synced_catalog(code, {"Hello"}, {})
        if code == "fr":
            catalog["Hello"] = "Bonjour"
        i18n.write_po(catalog, i18n.po_path(locale, code))
    result = i18n.missing(tmp_path, locale)
    assert result["fr"] == set()
    assert result["eo"] == {"Hello"}
    assert "en" not in result


def test_placeholder_mismatches_are_reported():
    catalog = {
        "": "Language: fr\n",
        "Version %(number)s": "Version %(numero)s",
        "Rate: 100%%": "Taux : 100",
        "Hello %(name)s": "Bonjour %(name)s",
        "Plain": "Simple",
        "%(n)s vote\0%(n)s votes": "%(n)s voix\0voix",
        "%(n)s entry\0%(n)s entries": "%(n)s entrée\0%(n)s entrées",
        "Untranslated %(x)s": "",
    }
    assert i18n.placeholder_mismatches(catalog) == [
        "%(n)s vote\0%(n)s votes",
        "Rate: 100%%",
        "Version %(number)s",
    ]
