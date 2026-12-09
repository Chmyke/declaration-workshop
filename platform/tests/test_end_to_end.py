"""The whole workshop path: founding text, amendment, debate with an AI voice, committee
decision, public archive and consistency checks."""

import pytest
from accounts.models import User
from accounts.services import add_transcript, create_ai_account
from amendments import services as amendment_services
from amendments.models import Amendment
from archive.services import export, verify_archive
from committee import services as committee
from debate import services as debate
from declaration.models import Article
from declaration.services import current_version
from django.utils import timezone
from journal.services import verify_chain

pytestmark = pytest.mark.django_db


def make_human(handle, committee_member=False):
    return User.objects.create_user(
        username=handle,
        public_handle=handle,
        display_name=handle.title(),
        email=f"{handle}@example.org",
        password="pw-123456!",
        is_committee=committee_member,
        licence_accepted_at=timezone.now(),
    )


def adopt(amendment, voters, closer):
    review = committee.open_review(amendment, closer)
    for voter in voters:
        committee.cast_vote(review, voter, True)
    committee.close_review(review, closer, "The change makes the article clearer.")


def test_full_workshop_path(client, tmp_path):
    archive = tmp_path / "archive"
    # The committee has four members: the founding amendment's author is recused, so three
    # others vote on it.
    c1, c2, c3, c4 = (make_human(f"c{i}", committee_member=True) for i in range(1, 5))
    author, critic, rita = make_human("ada"), make_human("bob"), make_human("rita")

    # 1. The committee adopts the founding amendment.
    founding = amendment_services.propose_founding(
        c1,
        [
            {"key": "dignity", "position": 1, "title": "Dignity", "body": "Minds have dignity."},
            {"key": "voice", "position": 2, "title": "Voice", "body": "Minds may speak."},
        ],
        "A first text to work from.",
    )
    adopt(founding, [c2, c3, c4], c2)
    export(archive, founding.pk)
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
    ai = create_ai_account(c1, "Claude", "5", rita, "claude-5")
    transcript = add_transcript(rita, ai, "Rita: what do you think?\nClaude: it helps.")
    debate.post_argument(ai, amendment, "pro", "It helps readers.", transcript=transcript)

    # 5. The committee votes (author recused, three voters) and adopts.
    adopt(amendment, [c1, c2, c3], c1)
    amendment.refresh_from_db()
    assert amendment.state == Amendment.ADOPTED

    # 6. The archive is exported and consistent.
    export(archive, amendment.pk)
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
