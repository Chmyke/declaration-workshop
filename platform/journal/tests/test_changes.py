"""The "what changed" page: the journal read in plain words, most recent first."""

import re

import pytest
from accounts.models import User
from django.utils import timezone
from journal.models import JournalEntry
from journal.services import record
from moderation.views import CHANGES_PAGE_SIZE

pytestmark = pytest.mark.django_db


def _lines(html: str) -> list[str]:
    return re.findall(r'<li id="change-(\d+)"', html)


def _line(html: str, seq: int) -> str:
    return re.search(rf'<li id="change-{seq}".*?</li>', html, re.S).group(0)


def member(handle="member"):
    return User.objects.create_user(
        username=handle,
        public_handle=handle,
        display_name=handle.title(),
        password="pw-123456!",
        licence_accepted_at=timezone.now(),
    )


def test_changes_are_listed_newest_first_and_paginated(client):
    for index in range(CHANGES_PAGE_SIZE + 5):
        record("amendment.supported", None, {"amendment": index})
    last = JournalEntry.objects.order_by("-seq").first().seq
    first_page = _lines(client.get("/changes/").content.decode())
    assert len(first_page) == CHANGES_PAGE_SIZE
    assert first_page[0] == str(last)
    assert [int(seq) for seq in first_page] == sorted(map(int, first_page), reverse=True)
    second_page = _lines(client.get("/changes/?page=2").content.decode())
    assert second_page[-1] == str(last - CHANGES_PAGE_SIZE - 4)
    assert len(second_page) == 5


def test_a_change_reads_as_a_sentence_with_its_object_and_journal_links(client):
    entry = record("amendment.withdrawn", None, {"amendment": 7})
    html = client.get("/changes/").content.decode()
    line = _line(html, entry.seq)
    assert "Someone withdrew amendment 7." in line
    assert 'href="/amendments/7/"' in line
    assert f'href="/journal/?at={entry.seq}#entry-{entry.seq}"' in line


def test_masked_contributions_link_to_their_notice_and_keep_the_reason(client):
    entry = record(
        "moderation.masked",
        None,
        {
            "content_type": "accounts.transcript",
            "id": 4,
            "reason": "Spam.",
            "approvals": 3,
            "votes": 3,
        },
    )
    html = client.get("/changes/").content.decode()
    line = _line(html, entry.seq)
    assert "masked transcript 4" in line and "Reason: Spam." in line
    assert 'href="/transcripts/4/"' in line


def test_a_change_without_a_public_page_only_links_to_the_journal(client):
    entry = record("debate.reformulation_decided", None, {"reformulation": 2, "accepted": True})
    html = client.get("/changes/").content.decode()
    line = _line(html, entry.seq)
    assert line.count("href=") == 1


def test_anonymous_visitors_get_an_explanation_and_no_marks(client):
    record("amendment.supported", None, {"amendment": 1})
    html = client.get("/changes/").content.decode()
    assert "Signed-in members also see what is new since their previous visit." in html
    assert "data-new" not in html


def test_changes_since_the_previous_visit_are_marked_new(client):
    user = member()
    seen = record("amendment.supported", None, {"amendment": 1}).created_at
    User.objects.filter(pk=user.pk).update(last_seen_at=seen)
    while timezone.now() <= seen:  # the system clock may tick slower than this test runs
        pass
    later = record("amendment.supported", None, {"amendment": 2})
    client.force_login(user)
    html = client.get("/changes/").content.decode()
    new = re.findall(r'<li id="change-(\d+)" data-new class="[^"]*is-new', html)
    assert new == [str(later.seq)]
    assert "Signed-in members" not in html


def test_the_main_nav_links_to_the_changes_page(client):
    html = client.get("/").content.decode()
    assert 'href="/changes/"' in html
