import pytest
from amendments import services
from amendments.models import Amendment, AmendmentRevision, Support
from amendments.tests.factories import make_amendment
from core.immutable import ImmutableError
from declaration.tests.factories import make_version
from django.core.exceptions import PermissionDenied, ValidationError
from journal.models import JournalEntry

pytestmark = pytest.mark.django_db


def events():
    return list(JournalEntry.objects.order_by("seq").values_list("event", flat=True))


def test_member_proposes_modify_on_current_version(member):
    v = make_version("a", 1, 1, "A", "x")
    amendment = services.propose(member, "modify", v, "A2", "y", None, "why")
    assert amendment.state == "open"
    assert amendment.latest_revision.proposed_title == "A2"
    assert events() == ["amendment.proposed"]


def test_modify_on_stale_version_refused(member):
    old = make_version("a", 1, 1, "A", "x")
    make_version("a", 2, 1, "A", "y")
    with pytest.raises(ValidationError):
        services.propose(member, "modify", old, "A2", "z", None, "why")
    assert Amendment.objects.count() == 0


def test_kind_rules(member):
    v = make_version("a", 1, 1, "A", "x")
    with pytest.raises(ValidationError):
        services.propose(member, "modify", v, "", "", None, "why")
    with pytest.raises(ValidationError):
        services.propose(member, "move", v, "", "", None, "why")
    with pytest.raises(ValidationError):
        services.propose(member, "create", None, "T", "B", None, "why")
    with pytest.raises(ValidationError):
        services.propose(member, "delete", None, "", "", None, "why")
    with pytest.raises(ValidationError):
        services.propose(member, "delete", v, "", "", None, "")
    with pytest.raises(ValidationError):
        services.propose(member, "founding", None, "T", "B", 1, "why")
    assert services.propose(member, "delete", v, "", "", None, "why").kind == "delete"
    assert (
        services.propose(member, "move", v, "", "", 5, "why").latest_revision.proposed_position == 5
    )
    assert services.propose(member, "create", None, "T", "B", 3, "why").target_version is None


def test_only_committee_proposes_founding(member, chair):
    items = [{"key": "preamble", "position": 1, "title": "P", "body": "b"}]
    with pytest.raises(PermissionDenied):
        services.propose_founding(member, items, "why")
    amendment = services.propose_founding(chair, items, "why")
    assert amendment.kind == "founding"
    assert amendment.founding_items.get().key == "preamble"


def test_two_revisions_both_visible(member):
    a = make_amendment(member, make_version("a", 1, 1, "A", "x"))
    services.revise(a, member, body="second")
    services.revise(a, member, body="third")
    revs = list(a.revisions.order_by("number"))
    assert [r.number for r in revs] == [1, 2, 3]
    assert [r.proposed_body for r in revs] == ["B", "second", "third"]
    assert revs[1].proposed_title == "T"
    with pytest.raises(ImmutableError):
        revs[0].delete()


def test_only_author_revises_and_withdraws(member, other):
    a = make_amendment(member, make_version("a", 1, 1, "A", "x"))
    with pytest.raises(PermissionDenied):
        services.revise(a, other, body="z")
    with pytest.raises(PermissionDenied):
        services.withdraw(a, other)


def test_withdrawn_cannot_be_revised(member):
    a = make_amendment(member, make_version("a", 1, 1, "A", "x"))
    services.withdraw(a, member)
    assert Amendment.objects.get(pk=a.pk).state == "withdrawn"
    with pytest.raises(ValidationError):
        services.revise(a, member, body="z")
    assert AmendmentRevision.objects.filter(amendment=a).count() == 1


def test_update_to_current(member):
    old = make_version("a", 1, 1, "A", "x")
    a = make_amendment(member, old)
    new = make_version("a", 2, 1, "A", "y")
    with pytest.raises(ValidationError):
        services.update_to_current(a, member)  # not needs_update
    Amendment.objects.filter(pk=a.pk).update(state="needs_update")
    a = Amendment.objects.get(pk=a.pk)
    services.update_to_current(a, member, body="rebased")
    a.refresh_from_db()
    assert a.state == "open"
    assert a.target_version == new
    assert a.latest_revision.number == 2
    assert events()[-1] == "amendment.updated"


def test_support_rules(member, other, ai_user, chair):
    a = make_amendment(ai_user, make_version("a", 1, 1, "A", "x"))  # AI may propose
    s = services.support(a, other)
    assert isinstance(s, Support)
    with pytest.raises(ValidationError):
        services.support(a, other)  # duplicate
    with pytest.raises(PermissionDenied):
        services.support(a, ai_user)
    b = make_amendment(member, a.target_version)
    with pytest.raises(PermissionDenied):
        services.support(b, member)  # self
    services.withdraw(b, member)
    with pytest.raises(ValidationError):
        services.support(b, other)  # closed


def test_every_action_is_journaled(member, other):
    a = make_amendment(member, make_version("a", 1, 1, "A", "x"))
    services.revise(a, member, body="z")
    services.support(a, other)
    services.withdraw(a, member)
    assert events() == [
        "amendment.proposed",
        "amendment.revised",
        "amendment.supported",
        "amendment.withdrawn",
    ]
    entry = JournalEntry.objects.get(event="amendment.supported")
    assert entry.payload == {"amendment": a.pk} and entry.actor_handle == "other"


def test_support_view_visitor_gets_403_and_writes_nothing(client, member):
    a = make_amendment(member, make_version("a", 1, 1, "A", "x"))
    before = JournalEntry.objects.count()
    assert client.post(f"/amendments/{a.pk}/support/").status_code == 403
    assert Support.objects.count() == 0
    assert JournalEntry.objects.count() == before


def test_public_pages_and_member_flow(client, member, other):
    v = make_version("a", 1, 1, "A", "x")
    assert client.get("/articles/a/amendments/").status_code == 200
    assert client.get("/amendments/new/").status_code == 403
    client.force_login(member)
    response = client.post(
        "/articles/a/amendments/new/",
        {"kind": "modify", "title": "A2", "body": "y", "rationale": "why"},
    )
    a = Amendment.objects.get()
    assert response.status_code == 302 and a.target_version == v
    assert client.get(f"/amendments/{a.pk}/").status_code == 200
    assert (
        client.post(
            f"/amendments/{a.pk}/revise/", {"title": "A3", "body": "q", "rationale": "r"}
        ).status_code
        == 302
    )
    assert a.revisions.count() == 2
    client.force_login(other)
    assert client.post(f"/amendments/{a.pk}/support/").status_code == 302
    assert client.post(f"/amendments/{a.pk}/withdraw/").status_code == 403
    assert Amendment.objects.get().state == "open"
    client.logout()
    assert "A3" in client.get(f"/amendments/{a.pk}/").content.decode()


# Final review


def test_responsible_human_cannot_support_their_ai_amendment(member, ai_user):
    a = make_amendment(ai_user, make_version("a", 1, 1, "A", "x"))
    assert ai_user.responsible_id == member.pk
    with pytest.raises(PermissionDenied):
        services.support(a, member)
    assert not Support.objects.exists()


def test_unrelated_integrity_error_on_support_is_not_masked(member, other, monkeypatch):
    from django.db import IntegrityError

    a = make_amendment(member, make_version("a", 1, 1, "A", "x"))

    def boom(*args, **kwargs):
        raise IntegrityError("unrelated")

    monkeypatch.setattr(Support.objects, "create", boom)
    with pytest.raises(IntegrityError):
        services.support(a, other)
