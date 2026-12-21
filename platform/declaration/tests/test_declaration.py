import pytest
from core.immutable import ImmutableError
from declaration.rendering import render_markdown
from declaration.services import current_text, current_version
from declaration.tests.factories import make_version

pytestmark = pytest.mark.django_db


def test_current_text_follows_positions_and_hides_deleted():
    make_version("b", 1, 2, "B1", "b")
    make_version("a", 1, 1, "A1", "a")
    make_version("a", 2, 3, "A2", "a2")
    make_version("c", 1, 4, "C1", "c")
    make_version("c", 2, 4, "C2", "", is_deleted=True)
    assert [(v.article.key, v.number) for v in current_text()] == [("b", 1), ("a", 2)]


def test_current_version_is_highest_number():
    v = make_version("a", 1, 1, "A1", "x")
    make_version("a", 2, 1, "A2", "y")
    assert current_version(v.article).number == 2


def test_history_lists_all_versions_in_order(client):
    make_version("a", 2, 1, "Second", "y")
    make_version("a", 1, 1, "First", "x")
    html = client.get("/articles/a/").content.decode()
    assert html.index("Version 1") < html.index("Version 2")
    assert "/articles/a/diff/1/2/" in html


def test_render_markdown_strips_script_keeps_strong():
    out = render_markdown("<script>alert(1)</script>**ok**")
    assert "<script" not in out
    assert "<strong>ok</strong>" in out


def test_render_markdown_strips_javascript_links():
    out = render_markdown("[x](javascript:alert(1)) [y](https://example.org)")
    assert "javascript:" not in out
    assert 'href="https://example.org"' in out


def test_public_views_are_open_to_anonymous(client):
    make_version("a", 1, 1, "A1", "one\n\ntwo")
    make_version("a", 2, 1, "A2", "one\n\nthree")
    assert client.get("/").status_code == 200
    assert client.get("/articles/a/").status_code == 200
    response = client.get("/articles/a/diff/1/2/")
    assert response.status_code == 200
    assert '<del class="diff-del">two</del>' in response.content.decode()


def test_unknown_article_or_version_is_404(client):
    make_version("a", 1, 1, "A1", "x")
    assert client.get("/articles/nope/").status_code == 404
    assert client.get("/articles/a/diff/1/9/").status_code == 404


def test_home_shows_current_text(client):
    make_version("a", 1, 1, "Rights", "**bold**")
    html = client.get("/").content.decode()
    assert "Rights" in html and "<strong>bold</strong>" in html


def test_existing_version_cannot_be_modified():
    v = make_version("a", 1, 1, "A1", "x")
    v.title = "changed"
    with pytest.raises(ImmutableError):
        v.save()
