"""Reading pages in the institutional style: text, article, differences, journal."""

import re

import pytest
from declaration.services import word_diff
from declaration.tests.factories import make_version
from journal.services import record
from journal.tests.helpers import raw_update_payload

pytestmark = pytest.mark.django_db


def _cards(html: str) -> list[str]:
    return re.findall(r'<article class="card[^"]*">(.*?)</article>', html, re.S)


def test_text_lists_articles_as_cards_with_their_version(client):
    make_version("a", 1, 1, "Dignity", "x")
    make_version("a", 2, 1, "Dignity", "y")
    make_version("b", 1, 2, "Safety", "z")
    cards = _cards(client.get("/").content.decode())
    assert len(cards) == 2
    assert "Dignity" in cards[0] and "Version 2" in cards[0]
    assert "Safety" in cards[1] and "Version 1" in cards[1]
    assert 'href="/articles/a/"' in cards[0]


def test_article_page_has_detail_layout_aside_and_history(client):
    make_version("a", 1, 1, "First", "x")
    make_version("a", 2, 1, "Second", "y")
    html = client.get("/articles/a/").content.decode()
    assert "page--detail" in html
    aside = re.search(r'<aside class="aside"[^>]*>(.*?)</aside>', html, re.S).group(1)
    assert "In force" in aside
    assert "Version 2" in aside
    assert 'href="/journal/"' in aside
    history = re.search(r'<ol class="history">(.*?)</ol>', html, re.S).group(1)
    assert history.index("Version 1") < history.index("Version 2")
    assert "/articles/a/diff/1/2/" in history


def test_removed_article_says_so_in_the_aside(client):
    make_version("a", 1, 1, "First", "x")
    make_version("a", 2, 1, "First", "", is_deleted=True)
    aside = re.search(
        r'<aside class="aside"[^>]*>(.*?)</aside>',
        client.get("/articles/a/").content.decode(),
        re.S,
    ).group(1)
    assert "Removed" in aside


def test_word_diff_marks_words():
    assert word_diff("one two three", "one four three") == [
        ("eq", "one "),
        ("del", "two"),
        ("ins", "four"),
        ("eq", " three"),
    ]


def test_word_diff_keeps_line_breaks_and_handles_empty_sides():
    assert word_diff("", "new text") == [("ins", "new text")]
    assert word_diff("old", "") == [("del", "old")]
    assert word_diff("a\n\nb.", "a\n\nb. c") == [("eq", "a\n\nb."), ("ins", " c")]
    assert word_diff("same", "same") == [("eq", "same")]


def test_word_diff_reassembles_both_sides():
    a = "The human ability to correct or stop a dangerous system.\n\nRespect matters."
    b = "The human ability to correct, pause or stop a system.\n\nRespect matters most."
    segments = word_diff(a, b)
    assert "".join(t for kind, t in segments if kind != "ins") == a
    assert "".join(t for kind, t in segments if kind != "del") == b


def test_diff_page_marks_words_not_unified_lines(client):
    make_version("a", 1, 1, "A1", "one\n\ntwo")
    make_version("a", 2, 1, "A2", "one\n\nthree")
    html = client.get("/articles/a/diff/1/2/").content.decode()
    assert '<del class="diff-del">two</del>' in html
    assert '<ins class="diff-ins">three</ins>' in html
    assert '<del class="diff-del">A1</del>' in html
    assert "@@" not in html


def test_journal_shows_short_hash_and_chain_check_link(client):
    entry = record("test.event", None, {"n": 1})
    html = client.get("/journal/").content.decode()
    assert re.search(r'<span class="hash"[^>]*>' + entry.hash[:8] + "</span>", html)
    assert entry.hash not in re.sub(r'title="[^"]*"', "", html)
    assert 'href="/journal/verify/"' in html


def test_chain_check_reports_an_intact_chain(client):
    record("test.event", None, {"n": 1})
    record("test.event", None, {"n": 2})
    html = client.get("/journal/verify/").content.decode()
    assert "The chain is intact" in html
    assert "2 entries" in html


def test_chain_check_names_tampered_entries(client):
    record("test.event", None, {"n": 1})
    record("test.event", None, {"n": 2})
    raw_update_payload(1, {"n": 9})
    html = client.get("/journal/verify/").content.decode()
    assert "The chain is broken" in html
    assert "#1" in html and "#2" in html
