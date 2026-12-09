import pytest
from accounts.models import Transcript, User
from accounts.services import add_transcript
from amendments import services as amendment_services
from amendments.tests.factories import make_amendment
from core.immutable import ImmutableError
from debate import services as debate_services
from declaration.tests.factories import make_version
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone
from journal.models import JournalEntry

pytestmark = pytest.mark.django_db


def make_human(handle):
    return User.objects.create_user(
        username=handle,
        public_handle=handle,
        display_name=handle.title(),
        password="pw-123456!",
        licence_accepted_at=timezone.now(),
    )


@pytest.fixture
def version():
    return make_version("a", 1, 1, "A", "x")


@pytest.fixture
def transcript(member, ai_user):
    return add_transcript(member, ai_user, "User: hi\nAI: hello")


def propose_as(author, version, transcript=None):
    return amendment_services.propose(author, "modify", version, "T", "B", None, "R", transcript)


def test_add_transcript_only_by_responsible(member, ai_user, committee_member):
    with pytest.raises(PermissionDenied):
        add_transcript(committee_member, ai_user, "text")
    with pytest.raises(PermissionDenied):
        add_transcript(member, member, "text")
    with pytest.raises(ValidationError):
        add_transcript(member, ai_user, "  ")
    t = add_transcript(member, ai_user, "text")
    assert (t.ai_account, t.uploaded_by) == (ai_user, member)


def test_add_transcript_journals_ids_only(member, ai_user):
    t = add_transcript(member, ai_user, "secret conversation text")
    entry = JournalEntry.objects.get(event="accounts.transcript_added")
    assert entry.payload == {"transcript": t.pk, "ai_account": ai_user.pk}
    assert entry.actor_handle == member.public_handle


def test_transcript_is_immutable(transcript):
    transcript.content = "changed"
    with pytest.raises(ImmutableError):
        transcript.save()
    with pytest.raises(ImmutableError):
        Transcript.objects.all().delete()


def test_ai_proposal_needs_its_own_transcript(member, ai_user, transcript, version):
    with pytest.raises(ValidationError):
        propose_as(ai_user, version)
    other_ai = make_human("zed")
    other_account = User.objects.create(
        public_handle="other-ai",
        display_name="Other",
        kind="ai",
        responsible=other_ai,
        licence_accepted_at=ai_user.licence_accepted_at,
    )
    foreign = add_transcript(other_ai, other_account, "x")
    with pytest.raises(ValidationError):
        propose_as(ai_user, version, foreign)
    amendment = propose_as(ai_user, version, transcript)
    assert amendment.latest_revision.transcript == transcript


def test_human_contribution_has_no_transcript(member, transcript, version):
    with pytest.raises(ValidationError):
        propose_as(member, version, transcript)


def test_ai_revision_needs_transcript(member, ai_user, transcript, version):
    amendment = propose_as(ai_user, version, transcript)
    with pytest.raises(ValidationError):
        amendment_services.revise(amendment, ai_user, rationale="R2")
    revision = amendment_services.revise(amendment, ai_user, transcript, rationale="R2")
    assert revision.transcript == transcript


def test_ai_argument_and_reformulation_need_transcript(member, ai_user, transcript, version):
    other = make_human("other")
    amendment = make_amendment(other, version)
    with pytest.raises(ValidationError):
        debate_services.post_argument(ai_user, amendment, "pro", "text")
    argument = debate_services.post_argument(
        ai_user, amendment, "pro", "text", transcript=transcript
    )
    assert argument.latest_revision.transcript == transcript
    with pytest.raises(ValidationError):
        debate_services.revise_argument(argument, ai_user, "more")
    revision = debate_services.revise_argument(argument, ai_user, "more", transcript=transcript)
    assert revision.transcript == transcript
    with pytest.raises(ValidationError):
        debate_services.reformulate(ai_user, amendment.latest_revision, "restated")
    reformulation = debate_services.reformulate(
        ai_user, amendment.latest_revision, "restated", transcript=transcript
    )
    assert reformulation.transcript == transcript
    with pytest.raises(ValidationError):
        debate_services.post_argument(other, amendment, "con", "x", transcript=transcript)


def test_ai_cannot_support_or_vote(member, ai_user, version):
    amendment = make_amendment(member, version)
    with pytest.raises(PermissionDenied):
        amendment_services.support(amendment, ai_user)


def test_acting_as_view_requires_being_the_responsible(client, member, ai_user, version):
    amendment = make_amendment(member, version)
    intruder = make_human("intruder")
    client.force_login(intruder)
    data = {"side": "pro", "body": "hi", "acting_as": ai_user.pk, "transcript_content": "t"}
    assert client.post(f"/amendments/{amendment.pk}/arguments/new/", data).status_code == 403
    assert not Transcript.objects.exists()


def test_acting_as_view_posts_with_transcript_and_public_page_shows_it(
    client, member, ai_user, version
):
    amendment = make_amendment(make_human("other"), version)
    client.force_login(member)
    data = {"side": "pro", "body": "AI view", "acting_as": ai_user.pk, "transcript_content": "log"}
    assert client.post(f"/amendments/{amendment.pk}/arguments/new/", data).status_code == 302
    transcript = Transcript.objects.get()
    client.logout()
    page = client.get(f"/amendments/{amendment.pk}/").content.decode()
    assert "AI view" in page
    assert "Claude" in page and ">AI<" in page
    assert f"/transcripts/{transcript.pk}/" in page
    public = client.get(f"/transcripts/{transcript.pk}/")
    assert public.status_code == 200 and "log" in public.content.decode()


def test_ai_post_without_transcript_via_view_writes_nothing(client, member, ai_user, version):
    amendment = make_amendment(make_human("other"), version)
    client.force_login(member)
    data = {"side": "pro", "body": "AI view", "acting_as": ai_user.pk}
    client.post(f"/amendments/{amendment.pk}/arguments/new/", data)
    assert not amendment.arguments.exists()


def test_transcript_upload_view(client, member, ai_user):
    client.force_login(member)
    response = client.post("/transcripts/new/", {"ai_account": ai_user.pk, "content": "text"})
    assert response.status_code == 302
    assert Transcript.objects.get().uploaded_by == member
    client.force_login(make_human("intruder"))
    assert (
        client.post("/transcripts/new/", {"ai_account": ai_user.pk, "content": "x"}).status_code
        == 403
    )
