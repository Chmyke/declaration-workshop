"""Twelve interface languages: order, direction and the machine translation banner."""

import pytest
from django.conf import settings
from django.utils import translation
from workshop.languages import LANGUAGES

pytestmark = pytest.mark.django_db


def test_twelve_languages_in_order():
    assert [lang.code for lang in LANGUAGES] == [
        "en", "fr", "es", "ar", "zh-hans", "ru", "pt", "de", "hi", "ja", "sw", "eo",
    ]  # fmt: skip
    assert [lang.code for lang in LANGUAGES if lang.rtl] == ["ar"]


def test_settings_languages_follow_the_list():
    assert settings.LANGUAGES == [(lang.code, lang.native_name) for lang in LANGUAGES]


def test_only_english_is_reviewed():
    assert [lang.code for lang in LANGUAGES if lang.reviewed] == ["en"]


def test_arabic_page_is_rtl(client):
    page = client.get("/", HTTP_ACCEPT_LANGUAGE="ar").content.decode()
    assert 'dir="rtl"' in page and 'lang="ar"' in page


def test_english_page_is_ltr(client):
    page = client.get("/", HTTP_ACCEPT_LANGUAGE="en").content.decode()
    assert 'dir="ltr"' in page and 'lang="en"' in page


def test_unreviewed_language_shows_banner(client):
    assert "Machine translation" not in client.get("/", HTTP_ACCEPT_LANGUAGE="en").content.decode()
    # translated banner text in Spanish, reviewed=False
    page = client.get("/", HTTP_ACCEPT_LANGUAGE="es").content.decode()
    assert 'class="banner banner--machine"' in page
    assert "Machine translation" not in page


def test_selector_shows_native_names(client):
    page = client.get("/", HTTP_ACCEPT_LANGUAGE="en").content.decode()
    for name in ("Español", "العربية", "简体中文", "Esperanto", "Kiswahili"):
        assert name in page


def test_page_is_translated(client):
    page = client.get("/", HTTP_ACCEPT_LANGUAGE="fr").content.decode()
    assert "Aller au contenu" in page


def test_plural_forms_follow_the_language():
    singular, plural = "%(counter)s supporter", "%(counter)s supporters"
    with translation.override("ru"):
        assert translation.ngettext(singular, plural, 2) % {"counter": 2} == "2 сторонника"
        assert translation.ngettext(singular, plural, 5) % {"counter": 5} == "5 сторонников"
    with translation.override("fr"):
        assert translation.ngettext(singular, plural, 0) % {"counter": 0} == "0 soutien"
