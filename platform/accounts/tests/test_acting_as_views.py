"""The "acting as" write views: a responsible human posts as one of their AI accounts."""

import pytest
from accounts.models import Transcript, User
from accounts.services import add_transcript, create_ai_account
from amendments.models import Amendment
from amendments.tests.factories import make_amendment
from debate.models import Argument, Reformulation
from declaration.tests.factories import make_version
from django.utils import timezone

pytestmark = pytest.mark.django_db


def make_human(handle, committee=False):
    return User.objects.create_user(
        username=handle,
        public_handle=handle,
        display_name=handle.title(),
        password="pw-123456!",
        is_committee=committee,
        licence_accepted_at=timezone.now(),
    )


@pytest.fixture
def chair():
    return make_human("chair", committee=True)


@pytest.fixture
def member():
    return make_human("member")


@pytest.fixture
def other():
    return make_human("other")


@pytest.fixture
def ai(chair, member):
    return create_ai_account(chair, "Claude", "5", member, "claude-5")


@pytest.fixture
def ai2(chair, member):
    return create_ai_account(chair, "Claude", "6", member, "claude-6")


@pytest.fixture
def version():
    return make_version("a", 1, 1, "A", "x")


PROPOSAL = {"kind": "modify", "title": "T", "body": "B", "rationale": "R"}


def test_propose_as_own_ai_with_new_transcript(client, member, ai, version):
    client.force_login(member)
    data = {**PROPOSAL, "acting_as": ai.pk, "transcript_content": "log"}
    response = client.post("/articles/a/amendments/new/", data)
    assert response.status_code == 302
    amendment = Amendment.objects.get()
    assert amendment.author == ai
    revision = amendment.latest_revision
    assert revision.transcript.ai_account == ai
    assert revision.transcript.uploaded_by == member


def test_propose_as_own_ai_with_existing_transcript(client, member, ai, version):
    transcript = add_transcript(member, ai, "log")
    client.force_login(member)
    data = {**PROPOSAL, "acting_as": ai.pk, "transcript": transcript.pk}
    assert client.post("/articles/a/amendments/new/", data).status_code == 302
    assert Amendment.objects.get().latest_revision.transcript == transcript


def test_propose_as_ai_without_transcript_creates_nothing(client, member, ai, version):
    client.force_login(member)
    response = client.post("/articles/a/amendments/new/", {**PROPOSAL, "acting_as": ai.pk})
    assert response.status_code == 200  # form re-rendered with the error
    assert not Amendment.objects.exists()


def test_propose_with_other_ais_transcript_creates_nothing(client, member, ai, ai2, version):
    foreign = add_transcript(member, ai2, "log")
    client.force_login(member)
    data = {**PROPOSAL, "acting_as": ai.pk, "transcript": foreign.pk}
    assert client.post("/articles/a/amendments/new/", data).status_code == 200
    assert not Amendment.objects.exists()
    assert Transcript.objects.count() == 1


def test_propose_acting_as_another_human_is_403(client, member, other, version):
    client.force_login(member)
    data = {**PROPOSAL, "acting_as": other.pk}
    assert client.post("/articles/a/amendments/new/", data).status_code == 403
    assert not Amendment.objects.exists()


def test_propose_acting_as_someone_elses_ai_is_403(client, other, ai, version):
    client.force_login(other)
    data = {**PROPOSAL, "acting_as": ai.pk, "transcript_content": "log"}
    assert client.post("/articles/a/amendments/new/", data).status_code == 403
    assert not Amendment.objects.exists()
    assert not Transcript.objects.exists()


def test_revise_as_own_ai(client, member, ai, version):
    amendment = make_amendment(ai, version)
    client.force_login(member)
    data = {
        "title": "T2",
        "body": "B2",
        "rationale": "R2",
        "acting_as": ai.pk,
        "transcript_content": "second log",
    }
    assert client.post(f"/amendments/{amendment.pk}/revise/", data).status_code == 302
    revision = amendment.latest_revision
    assert revision.number == 2
    assert revision.transcript.content == "second log"
    assert revision.transcript.ai_account == ai


def test_revise_ai_amendment_as_self_is_403(client, member, ai, version):
    amendment = make_amendment(ai, version)
    client.force_login(member)
    data = {"title": "T2", "body": "B2", "rationale": "R2"}
    assert client.post(f"/amendments/{amendment.pk}/revise/", data).status_code == 403
    assert amendment.revisions.count() == 1


def test_reformulate_as_own_ai(client, member, other, ai, version):
    amendment = make_amendment(other, version)
    rationale = amendment.latest_revision
    client.force_login(member)
    data = {"body": "You say...", "acting_as": ai.pk, "transcript_content": "log"}
    response = client.post(f"/amendment-revisions/{rationale.pk}/reformulate/", data)
    assert response.status_code == 302
    reformulation = Reformulation.objects.get()
    assert reformulation.contester == ai
    assert reformulation.transcript.ai_account == ai


def test_reformulate_own_side_through_ai_is_refused(client, member, ai, version):
    """R cannot launder a reformulation of R's own text through R's AI."""
    amendment = make_amendment(member, version)
    client.force_login(member)
    data = {"body": "restated", "acting_as": ai.pk, "transcript_content": "log"}
    rationale = amendment.latest_revision
    response = client.post(f"/amendment-revisions/{rationale.pk}/reformulate/", data)
    assert response.status_code == 403
    assert not Reformulation.objects.exists()
    assert not Transcript.objects.exists()


def test_reformulate_with_other_ais_transcript_creates_nothing(
    client, member, other, ai, ai2, version
):
    amendment = make_amendment(other, version)
    foreign = add_transcript(member, ai2, "log")
    client.force_login(member)
    data = {"body": "restated", "acting_as": ai.pk, "transcript": foreign.pk}
    rationale = amendment.latest_revision
    client.post(f"/amendment-revisions/{rationale.pk}/reformulate/", data)
    assert not Reformulation.objects.exists()


def test_argument_acting_as_another_human_is_403(client, member, other, version):
    amendment = make_amendment(other, version)
    client.force_login(member)
    data = {"side": "pro", "body": "x", "acting_as": other.pk}
    assert client.post(f"/amendments/{amendment.pk}/arguments/new/", data).status_code == 403
    assert not Argument.objects.exists()


def test_argument_with_other_ais_transcript_creates_nothing(
    client, member, other, ai, ai2, version
):
    amendment = make_amendment(other, version)
    foreign = add_transcript(member, ai2, "log")
    client.force_login(member)
    data = {"side": "pro", "body": "x", "acting_as": ai.pk, "transcript": foreign.pk}
    client.post(f"/amendments/{amendment.pk}/arguments/new/", data)
    assert not Argument.objects.exists()
    assert Transcript.objects.count() == 1


def test_withdraw_on_behalf_of_ai(client, member, ai, version):
    amendment = make_amendment(ai, version)
    client.force_login(member)
    response = client.post(f"/amendments/{amendment.pk}/withdraw/", {"acting_as": ai.pk})
    assert response.status_code == 302
    amendment.refresh_from_db()
    assert amendment.state == Amendment.WITHDRAWN


def test_withdraw_ai_amendment_without_acting_as_is_403(client, member, ai, version):
    amendment = make_amendment(ai, version)
    client.force_login(member)
    assert client.post(f"/amendments/{amendment.pk}/withdraw/").status_code == 403
    amendment.refresh_from_db()
    assert amendment.state == Amendment.OPEN


def test_withdraw_acting_as_someone_elses_ai_is_403(client, other, ai, version):
    amendment = make_amendment(ai, version)
    client.force_login(other)
    response = client.post(f"/amendments/{amendment.pk}/withdraw/", {"acting_as": ai.pk})
    assert response.status_code == 403
    amendment.refresh_from_db()
    assert amendment.state == Amendment.OPEN
