"""Every change says why: article versions (adopted, founding, removal) and the settled
states of an amendment (rejected, withdrawn, to update, masked)."""

import re
from html import unescape

import pytest
from accounts.models import User
from amendments import services as amendments
from amendments.models import Amendment
from amendments.why import explain_state
from committee import services as committee
from declaration.models import Article
from declaration.services import current_version
from declaration.tests.factories import make_version
from declaration.why import Vote, explain_version
from django.utils import timezone
from django.utils.translation import activate, override
from journal.models import JournalEntry
from moderation import services as moderation

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def english():
    """A request in another language leaves it active in the thread: start and end in English."""
    activate("en")
    yield
    activate("en")


def human(handle, committee_member=False):
    return User.objects.create_user(
        username=handle,
        public_handle=handle,
        display_name=handle.title(),
        password="pw-123456!",
        is_committee=committee_member,
        licence_accepted_at=timezone.now(),
    )


@pytest.fixture
def board(db):
    return [human(f"c{i}", committee_member=True) for i in range(1, 6)]


@pytest.fixture
def founded(board):
    """The founding text, proposed by c1 (recused) and adopted by c2, c3, c4."""
    founding = amendments.propose_founding(
        board[0],
        [{"key": "dignity", "position": 1, "title": "Dignity", "body": "Minds have dignity."}],
        "A first text to work from.",
    )
    decide(founding, board[1:4], [True, True, True], "Adopted as a starting point.")
    return current_version(Article.objects.get(key="dignity"))


def decide(amendment, voters, approvals, motivation):
    review = committee.open_review(amendment, voters[0])
    for voter, approve in zip(voters, approvals, strict=True):
        committee.cast_vote(review, voter, approve)
    return committee.close_review(review, voters[0], motivation)


def article_html(client, key="dignity"):
    return client.get(f"/articles/{key}/").content.decode()


# Versions


def test_adopted_version_explains_author_rationale_decision_votes_and_recusal(founded, board):
    author = board[4]  # a committee member proposing: recused from the decision
    amendment = amendments.propose(
        author,
        Amendment.MODIFY,
        founded,
        "Dignity",
        "Minds have inherent dignity.",
        None,
        "Inherent says it is not granted.",
    )
    decide(amendment, board[:3], [True, True, False], "Clearer, two to one.")
    why = explain_version(current_version(founded.article))
    assert why.amendment_id == amendment.pk
    assert why.author == author.public_handle
    assert why.rationale == "Inherent says it is not granted."
    assert why.decision == "adopted"
    assert why.motivation == "Clearer, two to one."
    assert why.votes == [Vote("c1", True), Vote("c2", True), Vote("c3", False)]
    assert why.recused == ["c5"]
    assert why.review_id == amendment.reviews.get().pk
    events = [JournalEntry.objects.get(seq=seq).event for seq in why.journal_seqs]
    assert events[0] == "amendment.proposed" and events[-1] == "committee.adopted"
    assert "committee.voted" in events


def test_article_page_shows_the_why_of_each_version(client, founded, board):
    amendment = amendments.propose(
        board[4], Amendment.MODIFY, founded, "Dignity", "Inherent dignity.", None, "Stronger."
    )
    decide(amendment, board[:3], [True, True, True], "Agreed.")
    html = article_html(client)
    assert html.count('class="why"') == 2
    assert "Why this article" in html and "Why this change" in html
    assert "Stronger." in html and "Agreed." in html
    assert "c1: for" in html
    assert f'href="/amendments/{amendment.pk}/"' in html
    seq = JournalEntry.objects.get(event="committee.adopted", payload__amendment=amendment.pk).seq
    assert f'href="/journal/?at={seq}#entry-{seq}"' in html


def test_founding_version_has_a_why(founded, board):
    why = explain_version(founded)
    assert why.known
    assert why.rationale == "A first text to work from."
    assert why.author == "c1" and why.recused == ["c1"]
    assert why.motivation == "Adopted as a starting point."


def test_removed_article_has_a_readable_why(client, founded, board):
    removal = amendments.propose(
        board[4], Amendment.DELETE, founded, "", "", None, "Covered elsewhere."
    )
    decide(removal, board[:3], [True, True, True], "Redundant.")
    removed = current_version(founded.article)
    assert removed.is_deleted
    assert explain_version(removed).rationale == "Covered elsewhere."
    response = client.get("/articles/dignity/")
    assert response.status_code == 200
    html = response.content.decode()
    assert "This article has been removed." in html
    assert "Covered elsewhere." in html and "Redundant." in html


def test_version_without_adoption_says_so(client):
    make_version("a", 1, 1, "Imported", "x")
    why = explain_version(Article.objects.get(key="a").versions.get())
    assert not why.known and why.votes == [] and why.journal_seqs == []
    assert "No adopted amendment is on record" in article_html(client, "a")


def test_diff_page_shows_the_why_of_the_newer_version(client, founded, board):
    amendment = amendments.propose(
        board[4], Amendment.MODIFY, founded, "Dignity", "Inherent dignity.", None, "Stronger."
    )
    decide(amendment, board[:3], [True, True, True], "Agreed.")
    html = client.get("/articles/dignity/diff/1/2/").content.decode()
    assert "Why this change" in html and "Stronger." in html


def test_anonymized_author_and_voter_never_show_their_old_handle(client, founded, board):
    author = human("ada")
    amendment = amendments.propose(
        author, Amendment.MODIFY, founded, "Dignity", "Inherent dignity.", None, "Stronger."
    )
    decide(amendment, board[:3], [True, True, True], "Agreed.")
    new_author = moderation.anonymize(author, requested_by=author)
    new_voter = moderation.anonymize(board[1], requested_by=board[1])
    why = explain_version(current_version(founded.article))
    assert why.author == new_author.public_handle
    assert Vote(new_voter.public_handle, True) in why.votes
    html = article_html(client)
    assert not re.search(r"\bada\b", html) and not re.search(r"\bc2\b", html)


def test_masked_adopted_amendment_shows_its_masking_notice_not_its_text(founded, board):
    amendment = amendments.propose(
        board[4], Amendment.MODIFY, founded, "Dignity", "Inherent dignity.", None, "Insulting."
    )
    decide(amendment, board[:3], [True, True, True], "Agreed.")
    moderation.mask(amendment, {member: True for member in board[:3]}, "Abusive rationale.")
    why = explain_version(current_version(founded.article))
    assert "Insulting." not in why.rationale
    assert why.rationale == "Masked content: Abusive rationale."


def test_free_texts_are_marked_as_original_language_outside_english(client, founded):
    english = article_html(client)
    assert "original language" not in english
    french = client.get("/articles/dignity/", HTTP_ACCEPT_LANGUAGE="fr").content.decode()
    assert "(dans la langue d'origine)" in french


# Amendment states


@pytest.fixture
def proposal(founded):
    return amendments.propose(
        human("ada"), Amendment.MODIFY, founded, "Dignity", "Inherent.", None, "Stronger."
    )


def test_open_under_review_and_adopted_need_no_sentence(proposal, board):
    assert explain_state(proposal) is None
    review = committee.open_review(proposal, board[0])
    proposal.refresh_from_db()
    assert explain_state(proposal) is None
    for member in board[:3]:
        committee.cast_vote(review, member, True)
    committee.close_review(review, board[0], "Agreed.")
    proposal.refresh_from_db()
    assert explain_state(proposal) is None


def test_rejected_amendment_gives_the_committee_motivation(proposal, board):
    decide(proposal, board[:3], [False, False, True], "It weakens the article.")
    proposal.refresh_from_db()
    assert explain_state(proposal) == (
        "The committee rejected this amendment. Its motivation: It weakens the article."
    )
    with override("fr"):
        assert "(dans la langue d'origine)" in explain_state(proposal)


def test_withdrawn_amendment_says_its_author_withdrew_it(proposal):
    amendments.withdraw(proposal, proposal.author)
    proposal.refresh_from_db()
    assert explain_state(proposal).startswith("Its author withdrew this amendment")


def test_outdated_amendment_names_the_version_in_force(proposal, founded, board):
    rival = amendments.propose(
        board[4], Amendment.MODIFY, founded, "Dignity", "Other.", None, "Other."
    )
    decide(rival, board[:3], [True, True, True], "Agreed.")
    proposal.refresh_from_db()
    assert proposal.state == Amendment.NEEDS_UPDATE
    assert "version 2 is now in force" in explain_state(proposal)


def test_masked_amendment_reuses_the_masking_notice(proposal, board):
    moderation.mask(proposal, {member: True for member in board[:3]}, "Advertising.")
    proposal.refresh_from_db()
    assert explain_state(proposal) == moderation.masked_notice(proposal)


def test_detail_and_list_pages_show_the_state_why(client, proposal):
    amendments.withdraw(proposal, proposal.author)
    detail = client.get(f"/amendments/{proposal.pk}/").content.decode()
    assert 'data-why="withdrawn"' in detail and "Its author withdrew" in detail
    listing = client.get("/articles/dignity/amendments/").content.decode()
    assert "Its author withdrew" in listing


def test_list_row_keeps_the_original_language_mention_of_a_long_motivation(client, proposal, board):
    decide(proposal, board[:3], [False, False, True], " ".join(["word"] * 80) + " END")
    html = client.get("/articles/dignity/amendments/", HTTP_ACCEPT_LANGUAGE="fr").content.decode()
    row = unescape(re.search(r'<p class="amendment-row__why">(.*?)</p>', html, re.S).group(1))
    assert "END" not in row and "…" in row
    assert row.rstrip().endswith("(dans la langue d'origine)")
