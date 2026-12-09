"""The whole workshop path: founding text, amendment, debate with an AI voice, committee
decision, public archive and consistency checks."""

import pytest
from accounts.models import User
from accounts.services import (
    accept_invitation,
    add_transcript,
    create_ai_account,
    create_invitation,
)
from amendments import services as amendment_services
from amendments.models import Amendment
from archive.services import verify_archive
from committee import services as committee
from debate import services as debate
from declaration.models import Article
from declaration.services import current_version
from django.utils import timezone
from journal.services import verify_chain

pytestmark = pytest.mark.django_db


def make_chair():
    """The bootstrap committee member: the only account created outside an invitation."""
    return User.objects.create_user(
        username="chair",
        public_handle="chair",
        display_name="Chair",
        email="chair@example.org",
        password="pw-123456!",
        is_committee=True,
        licence_accepted_at=timezone.now(),
    )


def invite(inviter, handle):
    """The committee invites a person, who accepts the invitation and the licence."""
    invitation = create_invitation(inviter, f"{handle}@example.org")
    return accept_invitation(invitation.token, handle, handle.title(), "pw-123456!", True)


def adopt(amendment, voters, closer, callbacks):
    review = committee.open_review(amendment, closer)
    for voter in voters:
        committee.cast_vote(review, voter, True)
    # The archive export hangs on the adoption signal, sent once the transaction commits.
    with callbacks(execute=True):
        committee.close_review(review, closer, "The change makes the article clearer.")


def test_full_workshop_path(client, settings, tmp_path, django_capture_on_commit_callbacks):
    archive = tmp_path / "archive"
    settings.ARCHIVE_PATH = str(archive)
    callbacks = django_capture_on_commit_callbacks

    # 0. The committee invites its members and the participants. Invited accounts are
    # promoted to the committee here, as an administrator would. The founding amendment's
    # author is recused, so three others vote on it.
    chair = make_chair()
    c2, c3, c4 = (invite(chair, handle) for handle in ("c2", "c3", "c4"))
    for member in (c2, c3, c4):
        member.is_committee = True
        member.save(update_fields=["is_committee"])
    author, critic, rita = (invite(chair, handle) for handle in ("ada", "bob", "rita"))
    assert not author.is_committee

    # 1. The committee adopts the founding amendment; the adoption exports the archive.
    founding = amendment_services.propose_founding(
        chair,
        [
            {"key": "dignity", "position": 1, "title": "Dignity", "body": "Minds have dignity."},
            {"key": "voice", "position": 2, "title": "Voice", "body": "Minds may speak."},
        ],
        "A first text to work from.",
    )
    adopt(founding, [c2, c3, c4], c2, callbacks)
    assert verify_archive(archive) == []

    # 2. A member proposes a modification.
    target = current_version(Article.objects.get(key="dignity"))
    amendment = amendment_services.propose(
        author,
        Amendment.MODIFY,
        target,
        "Dignity",
        "Minds have inherent dignity.",
        None,
        "Clearer.",
    )

    # 3. Another member reformulates the rationale, the author accepts, the contester contests.
    rationale = amendment.latest_revision
    reformulation = debate.reformulate(critic, rationale, "You say the text is clearer.")
    debate.decide_reformulation(reformulation, author, accept=True)
    con = debate.post_argument(critic, amendment, "con", "It is not clearer.", contests=rationale)
    assert con.contests_rationale == rationale

    # 4. An AI account, through its responsible human, adds an argument with a transcript.
    ai = create_ai_account(chair, "Claude", "5", rita, "claude-5")
    transcript = add_transcript(rita, ai, "Rita: what do you think?\nClaude: it helps.")
    debate.post_argument(ai, amendment, "pro", "It helps readers.", transcript=transcript)

    # 5. The committee votes (author recused, three voters) and adopts.
    adopt(amendment, [chair, c2, c3], chair, callbacks)
    amendment.refresh_from_db()
    assert amendment.state == Amendment.ADOPTED

    # 6. The adoption signal exported the new text; the archive matches the database.
    assert "Minds have inherent dignity." in (archive / "articles" / "01-dignity.md").read_text(
        encoding="utf-8"
    )
    assert verify_archive(archive) == []
    assert verify_chain() == []

    # 7. The public pages show the new version, the AI badge and the transcript link.
    article_page = client.get("/articles/dignity/").content.decode()
    assert "Minds have inherent dignity." in article_page
    amendment_page = client.get(f"/amendments/{amendment.pk}/").content.decode()
    assert ">AI<" in amendment_page
    assert "Claude" in amendment_page
    assert f"/transcripts/{transcript.pk}/" in amendment_page
    assert client.get(f"/transcripts/{transcript.pk}/").status_code == 200
