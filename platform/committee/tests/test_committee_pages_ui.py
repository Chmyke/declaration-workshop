"""Committee, account and moderation pages in the institutional style."""

import re

import pytest
from accounts.models import Invitation
from accounts.services import add_transcript, create_ai_account
from amendments.tests.factories import make_amendment
from committee import services
from committee.tests.conftest import make_human
from debate import services as debate_services
from debate.models import Reformulation
from debate.tests.factories import make_argument
from declaration.tests.factories import make_version
from django.urls import reverse
from moderation import services as moderation

pytestmark = pytest.mark.django_db


def _main(html: str) -> str:
    return re.search(r'<main id="content">(.*?)</main>', html, re.S).group(1)


def _aside(html: str) -> str:
    return re.search(r'<aside class="aside"[^>]*>(.*?)</aside>', html, re.S).group(1)


def _labels_match_fields(html: str) -> None:
    """Every visible field of the page body has a label pointing at it."""
    body = _main(html)
    ids = re.findall(r'<(?:input|textarea|select)(?![^>]*type="hidden")[^>]*\bid="([^"]+)"', body)
    assert ids, "no field found"
    for field_id in ids:
        assert f'for="{field_id}"' in body, field_id


def _buttons_are_btn(html: str) -> None:
    for button in re.findall(r"<button[^>]*>", _main(html)):
        assert 'class="btn' in button, button


@pytest.fixture
def v1(db):
    return make_version("a", 1, 1, "Safety", "old")


@pytest.fixture
def author(db):
    """The amendment's author sits on the committee: recused from its review."""
    return make_human("lena", committee=True)


@pytest.fixture
def amendment(author, v1):
    return make_amendment(author, v1, title="Stop button", body="new")


@pytest.fixture
def escalated(member, author, amendment):
    target = make_argument(author, amendment, "pro", "Pro text").latest_revision
    reformulation = debate_services.reformulate(member, target, "You say that pro.")
    reformulation.state = Reformulation.ESCALATED
    reformulation.save()
    return reformulation


# Committee navigation (ruling F)


def test_committee_link_only_for_committee_members(client, member, board):
    assert "/committee/" not in client.get("/").content.decode()
    client.force_login(member)
    assert "/committee/" not in client.get("/").content.decode()
    client.force_login(board[0])
    assert 'href="/committee/"' in client.get("/").content.decode()


# Dashboard


def test_dashboard_lists_in_the_institutional_style(client, board, amendment, escalated):
    client.force_login(board[0])
    html = client.get("/committee/").content.decode()
    assert 'class="wrap page' in html
    main = _main(html)
    assert main.count('class="amendment-list"') == 3
    assert "Stop button" in main
    assert f"amendment {amendment.pk} (" not in main  # no raw model string
    assert "You say that pro." in main
    _buttons_are_btn(html)


def test_dashboard_masked_reformulation_shows_the_notice(client, board, escalated):
    moderation.mask(escalated, {m: True for m in board[:3]}, "Insulting.")
    client.force_login(board[0])
    main = _main(client.get("/committee/").content.decode())
    assert "Masked content: Insulting." in main
    assert "You say that pro." not in main


# Review


def test_review_status_column_shows_votes_quorum_and_recused(client, board, author, amendment):
    review = services.open_review(amendment, board[0])
    services.cast_vote(review, board[0], True)
    services.cast_vote(review, board[1], False)
    client.force_login(board[2])
    html = client.get(f"/committee/reviews/{review.pk}/").content.decode()
    assert "page--detail" in html
    aside = _aside(html)
    assert "c1: approve" in aside and "c2: reject" in aside
    assert "2 / 3" in aside  # votes cast against the quorum
    assert "lena" in aside.split("Recused", 1)[1]
    _labels_match_fields(html)
    _buttons_are_btn(html)


def test_recused_member_sees_why_and_no_vote_form(client, board, author, amendment):
    review = services.open_review(amendment, board[0])
    client.force_login(author)
    main = _main(client.get(f"/committee/reviews/{review.pk}/").content.decode())
    assert "<form" not in main
    assert "You are recused" in main


def test_closed_review_shows_the_translated_decision(client, board, amendment):
    review = services.open_review(amendment, board[0])
    for m in board[:3]:
        services.cast_vote(review, m, True)
    services.close_review(review, board[0], "Sound.")
    html = client.get(f"/committee/reviews/{review.pk}/", HTTP_ACCEPT_LANGUAGE="fr").content
    html = html.decode()
    assert "Adopté par le comité" in _main(html)
    assert "Sound." in _main(html)


def test_review_of_masked_amendment_hides_its_title(client, board, amendment):
    review = services.open_review(amendment, board[0])
    moderation.mask(amendment, {m: True for m in board[:3]}, "Advertising.")
    html = client.get(f"/committee/reviews/{review.pk}/").content.decode()
    assert "Stop button" not in html
    assert "Safety" in _main(html)  # falls back to the targeted article's title


# Arbitration


def test_arbitration_shows_both_texts_and_status_column(client, board, member, escalated):
    services.cast_arbitration_vote(escalated, board[0], True)
    client.force_login(board[1])
    html = client.get(f"/committee/arbitrations/{escalated.pk}/").content.decode()
    assert "page--detail" in html
    main = _main(html)
    assert "Pro text" in main and "You say that pro." in main
    aside = _aside(html)
    assert "c1: uphold" in aside
    assert "1 / 3" in aside
    recused = aside.split("Recused", 1)[1]
    assert "lena" in recused  # author of the contested text, a committee member
    _labels_match_fields(html)
    _buttons_are_btn(html)


def test_arbitration_masked_texts_show_the_notice(client, board, escalated):
    moderation.mask(escalated, {m: True for m in board[:3]}, "Insulting.")
    argument = escalated.target.argument
    moderation.mask(argument, {m: True for m in board[:3]}, "Off topic.")
    main = _main(client.get(f"/committee/arbitrations/{escalated.pk}/").content.decode())
    assert "Masked content: Insulting." in main and "Masked content: Off topic." in main
    assert "You say that pro." not in main and "Pro text" not in main


def test_recused_arbiter_sees_why(client, author, board, escalated):
    client.force_login(author)
    main = _main(client.get(f"/committee/arbitrations/{escalated.pk}/").content.decode())
    assert "<form" not in main
    assert "You are recused" in main


# Accounts and moderation


def test_login_form_has_labels_and_buttons(client, db):
    html = client.get(reverse("accounts:login")).content.decode()
    assert 'class="form' in _main(html)
    _labels_match_fields(html)
    _buttons_are_btn(html)


def test_accept_form_has_labels_and_buttons(client, board):
    invitation = Invitation.objects.create(email="ada@example.org", invited_by=board[0])
    html = client.get(reverse("accounts:accept", args=[invitation.token])).content.decode()
    assert 'class="form' in _main(html)
    _labels_match_fields(html)
    _buttons_are_btn(html)


def test_accept_form_errors_are_announced(client, board):
    invitation = Invitation.objects.create(email="ada@example.org", invited_by=board[0])
    url = reverse("accounts:accept", args=[invitation.token])
    html = client.post(url, {"public_handle": "ada", "display_name": "Ada", "password": "x"})
    assert 'role="alert"' in _main(html.content.decode())


def test_transcript_pages(client, member):
    ai = create_ai_account(make_human("chair", committee=True), "Claude", "5", member, "claude-5")
    client.force_login(member)
    html = client.get("/transcripts/new/").content.decode()
    assert 'class="form' in _main(html)
    _labels_match_fields(html)
    _buttons_are_btn(html)
    transcript = add_transcript(member, ai, "Hello.")
    html = client.get(f"/transcripts/{transcript.pk}/").content.decode()
    assert 'class="transcript' in _main(html) and "Hello." in html


def test_anonymize_page_explains_and_uses_buttons(client, member):
    client.force_login(member)
    html = client.get("/account/anonymize/").content.decode()
    main = _main(html)
    assert 'class="card' in main
    _buttons_are_btn(html)
    assert 'class="btn" href="/"' in main  # cancel is a button-like link


def test_profile_says_past_stance_changes_stay_in_the_journal(client, member):
    client.force_login(member)
    main = _main(client.get("/account/").content.decode())
    assert "Anonymizing your account removes it." not in main
    assert "stay in the public journal" in main
