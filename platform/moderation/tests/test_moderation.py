import subprocess

import pytest
from accounts.models import Anonymization, Transcript, User
from accounts.services import add_transcript, create_ai_account, handle_hash
from amendments.tests.factories import make_amendment
from archive.services import export, verify_archive
from committee.rules import QuorumNotReached
from core.immutable import ImmutableError
from debate import services as debate
from debate.tests.factories import make_argument
from declaration.tests.factories import make_version
from django.core.exceptions import PermissionDenied, ValidationError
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


def test_author_party_is_recused(amendment, board, author, ai_user, version):
    votes = {board[0]: True, board[1]: True, author: True}
    with pytest.raises(PermissionDenied):
        mask(amendment, votes, REASON)
    # The responsible human of an AI author is recused too.
    ai_amendment = make_amendment(ai_user, version)
    author.is_committee = True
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


def test_masked_text_absent_from_contest_choices(
    client, amendment, other, board, yes, member_login
):
    argument = make_argument(other, amendment, body=SECRET_BODY)
    mask(argument, yes, REASON)
    mask(amendment, {board[0]: True, board[1]: True, board[3]: True}, "amendment reason")
    client.force_login(member_login)
    assert SECRET_BODY not in get_page(client, f"/amendments/{amendment.pk}/")
    assert SECRET_RATIONALE not in get_page(client, f"/amendments/{amendment.pk}/")


@pytest.fixture
def member_login(board):
    return board[4]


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
