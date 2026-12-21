import pytest


@pytest.mark.django_db
def test_home_is_public(client):
    response = client.get("/")
    assert response.status_code == 200


def test_languages():
    from django.conf import settings

    assert [code for code, _ in settings.LANGUAGES] == [
        "en", "fr", "es", "ar", "zh-hans", "ru", "pt", "de", "hi", "ja", "sw", "eo",
    ]  # fmt: skip
    assert settings.LANGUAGE_CODE == "en"


@pytest.mark.django_db
def test_home_shows_licence_links_and_htmx(client):
    html = client.get("/").content.decode()
    assert "https://www.gnu.org/licenses/agpl-3.0.html" in html
    assert "AGPL-3.0" in html
    assert "https://creativecommons.org/licenses/by-sa/4.0/" in html
    assert "CC BY-SA 4.0" in html
    assert '<script src="/static/vendor/htmx.min.js"' in html


def test_set_language_url_resolves():
    from django.urls import reverse

    assert reverse("set_language") == "/i18n/setlang/"


def test_settings_fail_closed_without_secret_key(monkeypatch):
    import importlib

    import pytest
    from django.core.exceptions import ImproperlyConfigured
    from workshop import settings

    monkeypatch.setenv("DJANGO_DEBUG", "0")
    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    with pytest.raises(ImproperlyConfigured):
        importlib.reload(settings)
    monkeypatch.setenv("DJANGO_DEBUG", "1")
    importlib.reload(settings)
