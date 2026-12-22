"""The previous visit of a member: set aside when a session starts, kept for the whole session,
and the reference of the "new" marks and of the "since your last visit" block."""

import re
from datetime import timedelta

import pytest
from accounts.middleware import SESSION_KEY, TOUCH_INTERVAL, VISIT_GAP
from accounts.models import User
from declaration.tests.factories import make_version
from django.utils import timezone
from journal.services import record

pytestmark = pytest.mark.django_db

NEW_MARK = re.compile(r"\bdata-new\b")


def _new_cards(html: str) -> list[str]:
    """Titles of the article cards marked new on the home page (the static mark)."""
    return re.findall(
        r'<article(?: data-new)? class="card is-new">'
        r'.*?<h2 class="card__title"><a [^>]*>([^<]*)</a>',
        html,
        re.S,
    )


def _away_since(user: User, delta: timedelta) -> None:
    User.objects.filter(pk=user.pk).update(last_seen_at=timezone.now() - delta)


def _last_seen_at(user: User, moment) -> None:
    """`user` was last seen at `moment`; returns once the clock has moved past it (the
    system clock may tick slower than these statements run)."""
    User.objects.filter(pk=user.pk).update(last_seen_at=moment)
    while timezone.now() <= moment:
        pass


def test_first_visit_marks_nothing_new(client, member):
    make_version("a", 1, 1, "Dignity", "x")
    record("amendment.supported", None, {"amendment": 1})
    client.force_login(member)
    html = client.get("/").content.decode()
    assert not NEW_MARK.search(html)
    assert "Since your last visit" not in html
    assert client.session[SESSION_KEY] is None
    member.refresh_from_db()
    assert member.last_seen_at is not None


def test_second_request_of_a_session_keeps_the_reference(client, member):
    _away_since(member, timedelta(days=1))
    make_version("a", 1, 1, "Dignity", "x")
    client.force_login(member)
    first = client.get("/").content.decode()
    assert _new_cards(first) == ["Dignity"]
    reference = client.session[SESSION_KEY]
    make_version("b", 1, 2, "Safety", "y")
    second = client.get("/").content.decode()
    assert client.session[SESSION_KEY] == reference
    assert _new_cards(second) == ["Dignity", "Safety"]


def test_arrivals_play_only_on_the_first_page_of_a_visit(client, member):
    _away_since(member, timedelta(days=1))
    make_version("a", 1, 1, "Dignity", "x")
    client.force_login(member)
    first = client.get("/").content.decode()
    assert '<article data-new class="card is-new">' in first
    second = client.get("/").content.decode()
    assert _new_cards(second) == ["Dignity"] and 'class="badge badge--new"' in second
    assert not NEW_MARK.search(second)


def test_an_htmx_fragment_leaves_the_arrivals_to_the_next_page(client, member):
    _away_since(member, timedelta(days=1))
    make_version("a", 1, 1, "Dignity", "x")
    client.force_login(member)
    client.get("/", headers={"HX-Request": "true"})
    assert NEW_MARK.search(client.get("/").content.decode())


def test_a_new_visit_plays_the_arrivals_again(client, member):
    _away_since(member, timedelta(days=1))
    make_version("a", 1, 1, "Dignity", "x")
    client.force_login(member)
    client.get("/")
    client.get("/")
    make_version("b", 1, 2, "Safety", "y")
    _away_since(member, timedelta(hours=2))
    assert NEW_MARK.search(client.get("/").content.decode())


def test_a_new_session_takes_the_previous_visit_as_reference(client, member):
    _away_since(member, timedelta(days=1))
    make_version("a", 1, 1, "Dignity", "x")
    client.force_login(member)
    client.get("/")
    member.refresh_from_db()
    visited = member.last_seen_at
    while timezone.now() <= visited:  # the system clock may tick slower than this test runs
        pass
    client.logout()
    make_version("b", 1, 2, "Safety", "y")
    client.force_login(member)
    html = client.get("/").content.decode()
    assert client.session[SESSION_KEY] == visited.isoformat()
    assert _new_cards(html) == ["Safety"]


def test_since_your_last_visit_lists_later_entries_newest_first(client, member):
    seen = record("amendment.supported", None, {"amendment": 1}).created_at
    _last_seen_at(member, seen)
    record("amendment.supported", None, {"amendment": 2})
    record("amendment.withdrawn", None, {"amendment": 3})
    client.force_login(member)
    html = client.get("/").content.decode()
    block = re.search(r'<section class="since"[^>]*>(.*?)</section>', html, re.S).group(1)
    assert "Since your last visit" in block
    assert "amendment 1" not in block
    assert block.index("withdrew amendment 3") < block.index("supported amendment 2")
    assert 'href="/changes/"' in block


def test_since_block_says_when_nothing_changed(client, member):
    seen = record("amendment.supported", None, {"amendment": 1}).created_at
    _last_seen_at(member, seen)
    client.force_login(member)
    html = client.get("/").content.decode()
    assert "Nothing has changed since your last visit." in html


def test_last_seen_is_written_at_most_once_per_interval(client, member):
    client.force_login(member)
    client.get("/")
    member.refresh_from_db()
    first = member.last_seen_at
    client.get("/")
    member.refresh_from_db()
    assert member.last_seen_at == first
    _away_since(member, TOUCH_INTERVAL + timedelta(seconds=1))
    client.get("/")
    member.refresh_from_db()
    assert member.last_seen_at > first


def test_anonymous_visitors_get_no_reference_and_no_block(client):
    make_version("a", 1, 1, "Dignity", "x")
    record("amendment.supported", None, {"amendment": 1})
    html = client.get("/").content.decode()
    assert "Since your last visit" not in html
    assert not NEW_MARK.search(html)
    assert SESSION_KEY not in client.session


def test_an_ai_account_request_is_tracked_like_any_member(client, ai_user):
    client.force_login(ai_user)
    assert client.get("/").status_code == 200
    ai_user.refresh_from_db()
    assert ai_user.last_seen_at is not None


def test_any_page_counts_as_a_visit(client, committee_member):
    client.force_login(committee_member)
    assert client.get("/journal/").status_code == 200
    committee_member.refresh_from_db()
    assert committee_member.last_seen_at is not None


def test_a_long_pause_in_the_same_session_starts_a_new_visit(client, member):
    client.force_login(member)
    client.get("/")
    _away_since(member, timedelta(hours=2))
    member.refresh_from_db()
    paused = member.last_seen_at
    client.get("/")
    assert client.session[SESSION_KEY] == paused.isoformat()
    assert VISIT_GAP < timedelta(hours=2)


def test_a_short_pause_in_the_same_session_keeps_the_reference(client, member):
    client.force_login(member)
    client.get("/")
    reference = client.session[SESSION_KEY]
    _away_since(member, timedelta(minutes=10))
    client.get("/")
    assert client.session[SESSION_KEY] == reference
