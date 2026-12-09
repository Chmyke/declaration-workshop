def test_home_is_public(client):
    response = client.get("/")
    assert response.status_code == 200


def test_languages():
    from django.conf import settings

    assert [code for code, _ in settings.LANGUAGES] == ["en", "fr"]
    assert settings.LANGUAGE_CODE == "en"
