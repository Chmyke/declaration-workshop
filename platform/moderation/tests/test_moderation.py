import subprocess

import pytest
from accounts.models import Anonymization, Invitation, Transcript, User
from accounts.services import (
    accept_invitation,
    add_transcript,
    create_ai_account,
    create_invitation,
    handle_hash,
)
from amendments.tests.factories import make_amendment
from archive.services import export, verify_archive
from committee import services as committee
from committee.models import Adoption
from committee.rules import QuorumNotReached
from core.immutable import ImmutableError
from debate import services as debate
from debate.tests.factories import make_argument
from declaration.tests.factories import make_version
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone
from journal.models import JournalEntry
from journal.services import verify_chain

from moderation.models import Masking
from moderation.services import anonymize, is_masked, mask, masked_notices

pytestmark = pytest.mark.django_db

SECRET_BODY = "unique-secret-body-text"
SECRET_TITLE = "unique-secret-title"
SECRET_RATIONALE = "unique-secret-rationale"
REASON = "Contains a personal attack."


@pytest.fixture
def version():
    return make_version("art-1", 1, 1, "Article one", "Body one")


@pytest.fixture
def amendment(author, version):
    return make_amendment(
        author, version, title=SECRET_TITLE, body=SECRET_BODY, rationale=SECRET_RATIONALE
    )


def get_page(client, url):
    response = client.get(url)
    assert response.status_code == 200
    return response.content.decode()


# Masking


def test_mask_hides_content_and_shows_reason(client, amendment, yes):
    url = f"/amendments/{amendment.pk}/"
    assert SECRET_BODY in get_page(client, url)
    masking = mask(amendment, yes, REASON)
    assert is_masked(amendment)
    page = get_page(client, url)
    for secret in (SECRET_BODY, SECRET_TITLE, SECRET_RATIONALE):
        assert secret not in page
    assert f"Masked content: {REASON}" in page
    assert set(masking.decided_by.all()) == set(yes)


def test_mask_records_only_yes_voters_and_journals(amendment, board):
    votes = {board[0]: True, board[1]: True, board[2]: True, board[3]: False}
    masking = mask(amendment, votes, REASON)
    assert set(masking.decided_by.all()) == set(board[:3])
    entry = JournalEntry.objects.get(event="moderation.masked")
    assert entry.payload["id"] == amendment.pk
    assert entry.payload["reason"] == REASON
    assert entry.payload["content_type"] == "amendments.amendment"
    assert verify_chain() == []


def test_mask_needs_quorum(amendment, board):
    with pytest.raises(QuorumNotReached):
        mask(amendment, {board[0]: True, board[1]: True}, REASON)
    assert not is_masked(amendment)


def test_mask_needs_majority(amendment, board):
    votes = {board[0]: True, board[1]: False, board[2]: False}
    with pytest.raises(ValidationError):
        mask(amendment, votes, REASON)
    assert not is_masked(amendment)


def test_mask_needs_reason(amendment, yes):
    with pytest.raises(ValidationError):
        mask(amendment, yes, "  ")


def test_author_on_committee_is_recused(amendment, board, author):
    author.is_committee = True
    author.save()
    with pytest.raises(PermissionDenied):
        mask(amendment, {board[0]: True, board[1]: True, author: True}, REASON)
    assert not is_masked(amendment)
    # Without the author the same vote passes: the refusal came from the recusal.
    mask(amendment, {board[0]: True, board[1]: True, board[2]: True}, REASON)


def test_responsible_of_ai_author_is_recused(board, author, ai_user, version):
    ai_amendment = make_amendment(ai_user, version)
    author.is_committee = True
    author.save()
    with pytest.raises(PermissionDenied):
        mask(ai_amendment, {board[0]: True, board[1]: True, author: True}, REASON)


def test_ai_committee_account_cannot_vote(amendment, board, ai_user):
    ai_user.is_committee = True
    ai_user.save()
    with pytest.raises(PermissionDenied):
        mask(amendment, {board[0]: True, board[1]: True, ai_user: True}, REASON)


def test_non_committee_voter_refused(amendment, board, other):
    with pytest.raises(PermissionDenied):
        mask(amendment, {board[0]: True, board[1]: True, other: True}, REASON)


def test_article_version_is_not_maskable(version, yes):
    with pytest.raises(ValidationError):
        mask(version, yes, REASON)
    assert not Masking.objects.exists()


def test_double_masking_refused(amendment, yes):
    mask(amendment, yes, REASON)
    with pytest.raises(ValidationError):
        mask(amendment, yes, "Again")
    assert Masking.objects.count() == 1


def test_masking_is_immutable(amendment, yes, board, other):
    masking = mask(amendment, yes, REASON)
    with pytest.raises(ImmutableError):
        masking.reason = "changed"
        masking.save()
    with pytest.raises(ImmutableError):
        masking.decided_by.add(other)
    with pytest.raises(ImmutableError):
        masking.decided_by.clear()
    with pytest.raises(ImmutableError):
        Masking.objects.all().delete()


def test_mask_argument_and_reformulation(client, amendment, other, board, yes):
    argument = make_argument(other, amendment, body="argument-secret")
    revision = argument.revisions.get()
    reformulation = debate.reformulate(board[4], revision, "reformulation-secret")
    url = f"/amendments/{amendment.pk}/"
    page = get_page(client, url)
    assert "argument-secret" in page and "reformulation-secret" in page
    mask(argument, yes, "argument reason")
    page = get_page(client, url)
    assert "argument-secret" not in page
    assert "Masked content: argument reason" in page
    assert "reformulation-secret" in page  # a separate contribution, masked on its own
    mask(reformulation, {board[0]: True, board[1]: True, board[2]: True}, "reformulation reason")
    page = get_page(client, url)
    assert "reformulation-secret" not in page
    assert "Masked content: reformulation reason" in page


def test_masked_text_absent_from_contest_choices(client, amendment, author, other, board, yes):
    """Contest choices excerpt contributions: they need an accepted reformulation first."""
    counterparty = board[4]
    argument = make_argument(other, amendment, body="argument-secret")
    argument_revision = argument.revisions.get()
    rationale_revision = amendment.latest_revision
    for target, decider in ((argument_revision, other), (rationale_revision, author)):
        reformulation = debate.reformulate(counterparty, target, "restated by the counterparty")
        debate.decide_reformulation(reformulation, decider, True)
    client.force_login(counterparty)
    url = f"/amendments/{amendment.pk}/"
    page = get_page(client, url)
    assert "bob: argument-secret" in page
    assert f"#1: {SECRET_RATIONALE}" in page
    mask(argument, yes, REASON)  # the argument alone: the amendment stays visible
    page = get_page(client, url)
    assert "argument-secret" not in page
    assert f"#1: {SECRET_RATIONALE}" in page
    mask(amendment, {board[0]: True, board[1]: True, board[3]: True}, "amendment reason")
    assert SECRET_RATIONALE not in get_page(client, url)


def test_mask_transcript(client, ai_user, author, yes):
    transcript = add_transcript(author, ai_user, "unique-transcript-content")
    assert "unique-transcript-content" in get_page(client, f"/transcripts/{transcript.pk}/")
    # The responsible human is on the author's side; the board votes.
    mask(transcript, yes, "private data")
    page = get_page(client, f"/transcripts/{transcript.pk}/")
    assert "unique-transcript-content" not in page
    assert "Masked content: private data" in page
    assert Transcript.objects.get(pk=transcript.pk).content == "unique-transcript-content"


# Archive


def test_masked_file_in_export_and_verified(tmp_path, amendment, yes):
    repo = tmp_path / "archive"
    export(repo)
    assert not (repo / "moderation" / "masked.md").exists()
    mask(amendment, yes, REASON)
    assert any("masked" in problem.lower() for problem in verify_archive(repo))
    export(repo)
    text = (repo / "moderation" / "masked.md").read_text(encoding="utf-8")
    assert f"amendment {amendment.pk}" in text and REASON in text
    assert SECRET_BODY not in text
    assert verify_archive(repo) == []
    assert masked_notices()[0].reason == REASON
    # Tampering with the committed record is detected.
    (repo / "moderation" / "masked.md").write_text("tampered\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=x", "-c", "user.email=x@invalid", "commit", "-m", "t"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    assert any("masked" in problem.lower() for problem in verify_archive(repo))


# Anonymization


def test_anonymize_replaces_identity(author):
    old_handle = author.public_handle
    anonymize(author, requested_by=author)
    author.refresh_from_db()
    assert author.display_name == "Anonymous contributor"
    assert author.public_handle.startswith("anon-") and len(author.public_handle) == 13
    assert author.email == ""
    assert not author.has_usable_password()
    assert Anonymization.objects.get(user=author).old_handle_hash == handle_hash(old_handle)
    assert author.username != old_handle


def test_anonymize_journals_the_cleared_stance(author):
    User.objects.filter(pk=author.pk).update(stance=1)
    author.refresh_from_db()
    anonymize(author, requested_by=author)
    author.refresh_from_db()
    assert author.stance is None
    events = list(JournalEntry.objects.order_by("seq").values_list("event", "payload"))
    stance_at = next(i for i, (event, _p) in enumerate(events) if event == "account.stance_changed")
    anonymized_at = next(i for i, (event, _p) in enumerate(events) if event == "account.anonymized")
    assert stance_at < anonymized_at
    assert events[stance_at][1] == {"user": author.pk, "old": 1, "new": None}
    # Recorded under the new handle: the journal never stores the old one.
    assert JournalEntry.objects.get(event="account.stance_changed").actor_handle == (
        author.public_handle
    )


def test_anonymize_without_stance_journals_no_stance_change(author):
    anonymize(author, requested_by=author)
    assert not JournalEntry.objects.filter(event="account.stance_changed").exists()


def test_anonymize_forgets_when_the_account_was_last_seen(author):
    User.objects.filter(pk=author.pk).update(last_seen_at=timezone.now())
    author.refresh_from_db()
    anonymize(author, requested_by=author)
    author.refresh_from_db()
    assert author.last_seen_at is None


def test_anonymize_by_committee_member_only_if_human_committee(author, other, chair, ai_user):
    with pytest.raises(PermissionDenied):
        anonymize(author, requested_by=other)
    anonymize(author, requested_by=chair)
    ai_user.is_committee = True
    with pytest.raises(PermissionDenied):
        anonymize(other, requested_by=ai_user)


def test_anonymize_twice_refused(author):
    anonymize(author, requested_by=author)
    with pytest.raises(ValidationError):
        anonymize(author, requested_by=author)


def test_anonymizing_responsible_keeps_the_ai(author, ai_user):
    anonymize(author, requested_by=author)
    ai_user.refresh_from_db()
    assert ai_user.public_handle == "claude-5"
    assert not Anonymization.objects.filter(user=ai_user).exists()


def test_old_handle_stays_reserved(author, chair):
    anonymize(author, requested_by=author)
    with pytest.raises(ValidationError):
        create_ai_account(chair, "X", "1", chair, "alice")


def test_old_identity_absent_everywhere(client, author, version, board, yes):
    amendment = make_amendment(author, version)
    make_argument(author, amendment, body="my argument")
    other_amendment = make_amendment(board[4], version)
    old_handle, old_name = author.public_handle, author.display_name
    anonymize(author, requested_by=author)
    author.refresh_from_db()
    pages = [
        "/",
        f"/articles/{version.article.key}/",
        f"/amendments/{amendment.pk}/",
        f"/articles/{version.article.key}/amendments/",
        f"/amendments/{other_amendment.pk}/",
        "/journal/",
    ]
    for url in pages:
        page = get_page(client, url)
        assert old_handle not in page, url
        assert old_name not in page, url
    assert author.public_handle in get_page(client, "/journal/")
    assert author.public_handle in get_page(client, f"/amendments/{amendment.pk}/")
    assert verify_chain() == []
    # Stored entries keep the old handle; only the display changes.
    assert JournalEntry.objects.filter(actor_handle=old_handle).exists()
    entry = JournalEntry.objects.get(event="account.anonymized")
    assert entry.payload == {"user": author.pk, "handle": author.public_handle}
    assert entry.actor_handle == author.public_handle


def test_old_identity_absent_from_transcript_page(client, author, ai_user):
    transcript = add_transcript(author, ai_user, "content")
    old_handle, old_name = author.public_handle, author.display_name
    anonymize(author, requested_by=author)
    page = get_page(client, f"/transcripts/{transcript.pk}/")
    assert old_handle not in page and old_name not in page
    assert User.objects.get(pk=author.pk).public_handle in page


# Masking and the committee


def test_masking_cancels_open_review(amendment, board, yes):
    review = committee.open_review(amendment, board[3])
    committee.cast_vote(review, board[4], True)
    mask(amendment, yes, REASON)
    review.refresh_from_db()
    assert not review.is_open
    events = list(JournalEntry.objects.order_by("seq").values_list("event", flat=True))
    assert events.index("committee.review_cancelled") < events.index("moderation.masked")
    entry = JournalEntry.objects.get(event="committee.review_cancelled")
    assert entry.payload["reason"] == "masked"
    assert verify_chain() == []


def test_masked_amendment_cannot_be_reviewed_or_adopted(amendment, board, yes):
    review = committee.open_review(amendment, board[3])
    for member in yes:
        committee.cast_vote(review, member, True)
    mask(amendment, {board[0]: True, board[1]: True, board[4]: True}, REASON)
    with pytest.raises(ValidationError):
        committee.close_review(review, board[3], "Adopted anyway")
    with pytest.raises(ValidationError):
        committee.open_review(amendment, board[3])
    assert not Adoption.objects.exists()


# Self-service anonymization view


def test_anonymize_view_asks_for_confirmation(client, author):
    client.force_login(author)
    page = get_page(client, "/account/anonymize/")
    assert "<form" in page and "csrfmiddlewaretoken" in page
    assert User.objects.get(pk=author.pk).display_name == author.display_name


def test_anonymize_view_post_anonymizes_and_logs_out(client, author):
    client.force_login(author)
    response = client.post("/account/anonymize/")
    assert response.status_code == 302 and response.url == "/"
    assert User.objects.get(pk=author.pk).display_name == "Anonymous contributor"
    assert "_auth_user_id" not in client.session


def test_anonymize_view_needs_login(client):
    for method in (client.get, client.post):
        response = method("/account/anonymize/")
        assert response.status_code == 302 and response.url.startswith("/accounts/login/")


def test_anonymize_view_link_in_nav(client, author):
    assert "/account/anonymize/" not in get_page(client, "/")
    client.force_login(author)
    assert "/account/anonymize/" in get_page(client, "/")


# Minor rules


def test_anon_prefix_reserved(chair):
    with pytest.raises(ValidationError):
        create_ai_account(chair, "X", "1", chair, "anon-abcd1234")


def test_anonymize_clears_names_and_invitation_email(author, chair):
    invitation = create_invitation(chair, author.email)
    accept_invitation(invitation.token, "someone", "Someone", "pw-123456!", True)
    Invitation.objects.filter(pk=invitation.pk).update(email=author.email)
    author.first_name, author.last_name = "Alice", "Martin"
    author.save()
    anonymize(author, requested_by=author)
    author.refresh_from_db()
    assert (author.first_name, author.last_name) == ("", "")
    assert Invitation.objects.get(pk=invitation.pk).email == ""


def test_unexpected_integrity_error_is_not_masked(amendment, yes, monkeypatch):
    from django.db import IntegrityError

    def boom(*args, **kwargs):
        raise IntegrityError("unrelated")

    monkeypatch.setattr(Masking.objects, "create", boom)
    with pytest.raises(IntegrityError):
        mask(amendment, yes, REASON)


def test_masking_open_amendment_rejects_it_and_leaves_dashboard(client, amendment, board, yes):
    client.force_login(board[3])
    assert f"/amendments/{amendment.pk}/" in get_page(client, "/committee/")
    mask(amendment, yes, REASON)
    amendment.refresh_from_db()
    assert amendment.state == "rejected"
    assert f"/amendments/{amendment.pk}/" not in get_page(client, "/committee/")
    entry = JournalEntry.objects.get(event="moderation.masked")
    assert entry.payload["amendment_state"] == "rejected"
    assert verify_chain() == []


def test_masking_under_review_amendment_rejects_it(client, amendment, board, yes):
    review = committee.open_review(amendment, board[3])
    client.force_login(board[3])
    page = get_page(client, f"/committee/reviews/{review.pk}/")
    assert f"/amendments/{amendment.pk}/" in page
    mask(amendment, yes, REASON)
    amendment.refresh_from_db()
    assert amendment.state == "rejected"
    assert f"/amendments/{amendment.pk}/" not in get_page(client, "/committee/")


def test_masking_withdrawn_amendment_keeps_its_state(amendment, yes):
    from amendments import services as amendment_services

    amendment_services.withdraw(amendment, amendment.author)
    mask(amendment, yes, REASON)
    amendment.refresh_from_db()
    assert amendment.state == "withdrawn"
