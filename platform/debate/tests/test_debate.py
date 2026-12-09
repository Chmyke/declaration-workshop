from datetime import timedelta

import pytest
from amendments.tests.factories import make_amendment
from debate import services
from debate.models import Argument, ArgumentRevision, Reformulation
from debate.rules import MAX_REFUSALS, REFORMULATION_TIMEOUT
from debate.tests.factories import make_argument
from declaration.tests.factories import make_version
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from journal.models import JournalEntry

pytestmark = pytest.mark.django_db


@pytest.fixture
def amendment(member):
    return make_amendment(member, make_version("a", 1, 1, "A", "x"))


def events():
    return list(JournalEntry.objects.order_by("seq").values_list("event", flat=True))


def pro(author, amendment):
    return make_argument(author, amendment, "pro", "Pro text")


def accepted(contester, target, decider):
    r = services.reformulate(contester, target, "restated")
    services.decide_reformulation(r, decider, True)
    return r


def test_contest_requires_accepted_reformulation(member, other, amendment):
    target = pro(member, amendment).latest_revision
    with pytest.raises(PermissionDenied):
        services.post_argument(other, amendment, "con", "no", contests=target)
    r = services.reformulate(other, target, "You say that...")
    with pytest.raises(PermissionDenied):  # still pending
        services.post_argument(other, amendment, "con", "no", contests=target)
    services.decide_reformulation(r, member, True)
    con = services.post_argument(other, amendment, "con", "no", contests=target)
    assert con.contests == target
    assert events() == [
        "amendment.proposed",
        "debate.argued",
        "debate.reformulated",
        "debate.reformulation_decided",
        "debate.argued",
    ]


def test_each_contester_reformulates_for_themselves(member, other, third, amendment):
    target = pro(member, amendment).latest_revision
    accepted(other, target, member)
    assert services.can_contest(other, target)
    assert not services.can_contest(third, target)
    with pytest.raises(PermissionDenied):
        services.post_argument(third, amendment, "con", "no", contests=target)


def test_uncontesting_con_argument_needs_no_reformulation(member, other, amendment):
    con = services.post_argument(other, amendment, "con", "Independent point")
    assert con.contests_id is None and con.contests_rationale_id is None
    assert con.latest_revision.body == "Independent point"


def test_rationale_can_be_contested_after_reformulation(member, other, amendment):
    rationale = amendment.latest_revision
    with pytest.raises(PermissionDenied):
        services.post_argument(other, amendment, "con", "no", contests=rationale)
    accepted(other, rationale, member)
    con = services.post_argument(other, amendment, "con", "no", contests=rationale)
    assert con.contests_rationale == rationale and con.contests_id is None


def test_ai_argument_reformulation_decided_by_responsible(member, other, ai_user, amendment):
    target = pro(ai_user, amendment).latest_revision
    r = services.reformulate(other, target, "You say that...")
    with pytest.raises(PermissionDenied):
        services.decide_reformulation(r, ai_user, True)
    with pytest.raises(PermissionDenied):
        services.decide_reformulation(r, other, True)
    services.decide_reformulation(r, member, True)  # member is ai_user.responsible
    r.refresh_from_db()
    assert r.state == "accepted" and r.decided_at is not None


def test_only_target_author_decides_and_only_once(member, other, third, amendment):
    target = pro(member, amendment).latest_revision
    r = services.reformulate(other, target, "restated")
    with pytest.raises(PermissionDenied):
        services.decide_reformulation(r, third, True)
    services.decide_reformulation(r, member, False)
    with pytest.raises(ValidationError):
        services.decide_reformulation(r, member, True)


def test_timeout_boundary(member, other, amendment):
    target = pro(member, amendment).latest_revision
    t0 = timezone.now()
    r = services.reformulate(other, target, "restated")
    Reformulation.objects.filter(pk=r.pk).update(created_at=t0)
    assert REFORMULATION_TIMEOUT == timedelta(days=7)
    just_before = t0 + timedelta(days=7) - timedelta(seconds=1)
    assert services.needs_escalation(other, target, just_before) is False
    assert services.needs_escalation(other, target, t0 + timedelta(days=7)) is True
    assert services.escalate_due(just_before) == []
    done = services.escalate_due(t0 + timedelta(days=7))
    assert [x.pk for x in done] == [r.pk]
    r.refresh_from_db()
    assert r.state == "escalated"
    assert events()[-1] == "debate.escalated"
    assert services.escalate_due(t0 + timedelta(days=30)) == []


def test_three_refusals_escalate(member, other, amendment):
    target = pro(member, amendment).latest_revision
    ids = []
    for i in range(MAX_REFUSALS):
        assert services.needs_escalation(other, target, timezone.now()) is False
        r = services.reformulate(other, target, f"try {i}")
        services.decide_reformulation(r, member, False)
        ids.append(r.pk)
    now = timezone.now()
    assert services.needs_escalation(other, target, now) is True
    done = services.escalate_due(now)
    assert [x.pk for x in done] == [ids[-1]]
    assert Reformulation.objects.filter(state="refused").count() == MAX_REFUSALS - 1
    assert services.escalate_due(now) == []  # never twice while an escalated one exists


def test_acceptance_is_bound_to_revision(member, other, amendment):
    argument = pro(member, amendment)
    old = argument.latest_revision
    accepted(other, old, member)
    assert services.can_contest(other, old)
    new = services.revise_argument(argument, member, "Pro text v2")
    assert new.number == 2
    assert services.can_contest(other, new) is False
    assert services.can_contest(other, old) is True
    with pytest.raises(PermissionDenied):
        services.post_argument(other, amendment, "con", "no", contests=new)


def test_revise_argument_author_only(member, other, amendment):
    argument = pro(member, amendment)
    with pytest.raises(PermissionDenied):
        services.revise_argument(argument, other, "hijack")
    assert argument.revisions.count() == 1


def test_one_pending_reformulation_per_target(member, other, amendment):
    target = pro(member, amendment).latest_revision
    services.reformulate(other, target, "one")
    with pytest.raises(ValidationError):
        services.reformulate(other, target, "two")


def test_validation_and_state_rules(member, other, amendment, db):
    with pytest.raises(ValidationError):
        services.post_argument(member, amendment, "neutral", "x")
    with pytest.raises(ValidationError):
        services.post_argument(member, amendment, "pro", "  ")
    with pytest.raises(ValidationError):
        services.reformulate(other, amendment.latest_revision, "  ")
    from amendments.services import withdraw

    withdraw(amendment, member)
    with pytest.raises(ValidationError):
        services.post_argument(member, amendment, "pro", "late")
    with pytest.raises(ValidationError):
        services.reformulate(other, amendment.latest_revision, "late")


def test_contest_must_stay_on_same_amendment(member, other, amendment):
    elsewhere = make_amendment(member, make_version("b", 1, 1, "B", "y"))
    target = pro(member, elsewhere).latest_revision
    accepted(other, target, member)
    with pytest.raises(ValidationError):
        services.post_argument(other, amendment, "con", "no", contests=target)


def test_visitor_style_users_cannot_write(amendment, member):
    from accounts.models import User

    unlicensed = User.objects.create_user(
        username="u", public_handle="u", display_name="U", password="pw-123456!"
    )
    with pytest.raises(PermissionDenied):
        services.post_argument(unlicensed, amendment, "pro", "x")
    with pytest.raises(PermissionDenied):
        services.reformulate(unlicensed, amendment.latest_revision, "x")


def test_db_constraints(member, other, amendment):
    target = pro(member, amendment).latest_revision
    with pytest.raises(IntegrityError), transaction.atomic():
        Reformulation.objects.create(contester=other, body="none")
    with pytest.raises(IntegrityError), transaction.atomic():
        Reformulation.objects.create(
            contester=other,
            body="both",
            target_argument_revision=target,
            target_rationale_revision=amendment.latest_revision,
        )


def test_argument_is_immutable(member, amendment):
    from core.immutable import ImmutableError

    argument = pro(member, amendment)
    argument.side = "con"
    with pytest.raises(ImmutableError):
        argument.save()
    assert Argument.objects.count() == 1 and ArgumentRevision.objects.count() == 1


def test_escalate_command(member, other, amendment):
    from django.core.management import call_command

    target = pro(member, amendment).latest_revision
    r = services.reformulate(other, target, "restated")
    Reformulation.objects.filter(pk=r.pk).update(
        created_at=timezone.now() - REFORMULATION_TIMEOUT - timedelta(minutes=1)
    )
    call_command("escalate_reformulations")
    r.refresh_from_db()
    assert r.state == "escalated"


def test_views_flow(client, member, other, amendment):
    page = f"/amendments/{amendment.pk}/"
    assert client.post(f"{page}arguments/new/", {"side": "pro", "body": "x"}).status_code == 403
    client.force_login(member)
    response = client.post(f"{page}arguments/new/", {"side": "pro", "body": "My point"})
    assert response.status_code == 302
    argument = Argument.objects.get()
    rev = argument.latest_revision
    client.force_login(other)
    assert client.get(page).status_code == 200
    r = client.post(f"/argument-revisions/{rev.pk}/reformulate/", {"body": "You say X"})
    assert r.status_code == 302
    ref = Reformulation.objects.get()
    assert (
        client.post(f"/reformulations/{ref.pk}/decide/", {"decision": "accept"}).status_code == 403
    )
    html = client.get(page).content.decode()
    assert "My point" in html and "You say X" in html and "pending" in html
    client.force_login(member)
    assert (
        client.post(f"/reformulations/{ref.pk}/decide/", {"decision": "accept"}).status_code == 302
    )
    ref.refresh_from_db()
    assert ref.state == "accepted"
    client.force_login(other)
    response = client.post(
        f"{page}arguments/new/",
        {"side": "con", "body": "Counter", "contests": f"arg:{rev.pk}"},
    )
    assert response.status_code == 302
    assert Argument.objects.get(side="con").contests == rev
    client.logout()
    assert "Counter" in client.get(page).content.decode()
    assert (
        client.post(
            f"/amendment-revisions/{amendment.latest_revision.pk}/reformulate/", {"body": "x"}
        ).status_code
        == 403
    )


def test_author_and_responsible_cannot_reformulate_own_text(member, ai_user, amendment):
    own = pro(member, amendment).latest_revision
    with pytest.raises(PermissionDenied):
        services.reformulate(member, own, "my own text")
    ai_target = pro(ai_user, amendment).latest_revision
    with pytest.raises(PermissionDenied):
        services.reformulate(ai_user, ai_target, "self")
    with pytest.raises(PermissionDenied):  # member is the AI's responsible
        services.reformulate(member, ai_target, "self by proxy")
    assert Reformulation.objects.count() == 0
    assert services.can_reformulate(member, own) is False


def test_own_text_shows_no_reformulate_form(client, member, other, amendment):
    rev = pro(member, amendment).latest_revision
    url = f"/argument-revisions/{rev.pk}/reformulate/"
    client.force_login(member)
    assert url not in client.get(f"/amendments/{amendment.pk}/").content.decode()
    client.force_login(other)
    assert url in client.get(f"/amendments/{amendment.pk}/").content.decode()


def test_no_escalation_on_closed_amendment(member, other, amendment):
    from amendments.services import withdraw

    target = pro(member, amendment).latest_revision
    r = services.reformulate(other, target, "restated")
    withdraw(amendment, member)
    later = timezone.now() + REFORMULATION_TIMEOUT + timedelta(days=1)
    assert services.escalate_due(later) == []
    r.refresh_from_db()
    assert r.state == "pending"


def test_no_new_reformulation_once_contestable(member, other, amendment):
    target = pro(member, amendment).latest_revision
    accepted(other, target, member)
    with pytest.raises(ValidationError):
        services.reformulate(other, target, "again")
    assert services.can_reformulate(other, target) is False


def test_escalate_skips_pair_already_able_to_contest(member, other, amendment):
    target = pro(member, amendment).latest_revision
    for i in range(MAX_REFUSALS):
        r = services.reformulate(other, target, f"try {i}")
        services.decide_reformulation(r, member, False)
    accepted(other, target, member)
    assert services.escalate_due(timezone.now()) == []
    assert not Reformulation.objects.filter(state="escalated").exists()


def test_escalated_journal_records_reason(member, other, third, amendment):
    target = pro(member, amendment).latest_revision
    r = services.reformulate(other, target, "slow")
    Reformulation.objects.filter(pk=r.pk).update(
        created_at=timezone.now() - REFORMULATION_TIMEOUT - timedelta(minutes=1)
    )
    for i in range(MAX_REFUSALS):
        x = services.reformulate(third, target, f"try {i}")
        services.decide_reformulation(x, member, False)
    services.escalate_due(timezone.now())
    reasons = sorted(
        e.payload["reason"] for e in JournalEntry.objects.filter(event="debate.escalated")
    )
    assert reasons == ["refusals", "timeout"]


def make_ai(chair, responsible, handle):
    from accounts.services import add_transcript, create_ai_account

    ai = create_ai_account(chair, "Claude", "5", responsible, handle)
    return ai, add_transcript(responsible, ai, "log")


def test_party_cannot_reformulate_its_own_side(chair, member, other, ai_user, amendment):
    """R's AI cannot restate R's text, nor can two AIs of one responsible restate each other."""
    from accounts.services import add_transcript

    own = pro(member, amendment).latest_revision
    transcript = add_transcript(member, ai_user, "log")
    assert not services.can_reformulate(ai_user, own)
    with pytest.raises(PermissionDenied):
        services.reformulate(ai_user, own, "restated", transcript=transcript)

    ai_text = make_argument(ai_user, amendment, "pro", "AI text").latest_revision
    sibling, sibling_transcript = make_ai(chair, member, "claude-6")
    assert not services.can_reformulate(sibling, ai_text)
    with pytest.raises(PermissionDenied):
        services.reformulate(sibling, ai_text, "restated", transcript=sibling_transcript)
    # The human behind both is on the same side too.
    assert not services.can_reformulate(member, ai_text)


def test_other_humans_ai_can_reformulate_and_contest(chair, member, other, amendment):
    target = pro(member, amendment).latest_revision
    their_ai, transcript = make_ai(chair, other, "other-ai")
    assert services.can_reformulate(their_ai, target)
    r = services.reformulate(their_ai, target, "You say...", transcript=transcript)
    services.decide_reformulation(r, member, True)
    assert services.can_contest(their_ai, target)
    con = services.post_argument(
        their_ai, amendment, "con", "no", contests=target, transcript=transcript
    )
    assert con.contests == target


# Final review


def test_escalate_due_never_locks_after_a_journal_write_in_one_transaction(
    member, other, third, amendment, monkeypatch
):
    """Each overdue case is escalated in its own transaction (lock, then journal), so no row
    lock follows a journal write: no deadlock with decide_reformulation or arbitration.
    The journal head lock taken inside record() is excluded: it is the lock being protected."""
    import contextlib

    from django.db.models.query import QuerySet

    t0 = timezone.now()
    target = pro(member, amendment).latest_revision
    for contester in (other, third):
        r = services.reformulate(contester, target, "restated")
        Reformulation.objects.filter(pk=r.pk).update(created_at=t0)
    log = []
    real_record = services.record
    real_sfu = QuerySet.select_for_update
    real_atomic = transaction.atomic

    def spy_record(*args, **kwargs):
        log.append("record")
        return real_record(*args, **kwargs)

    def spy_sfu(self, *args, **kwargs):
        if self.model.__name__ != "JournalHead":  # record's own lock is the one we protect
            log.append("lock")
        return real_sfu(self, *args, **kwargs)

    @contextlib.contextmanager
    def spy_atomic(*args, **kwargs):
        log.append("begin")
        with real_atomic(*args, **kwargs):
            yield
        log.append("end")

    monkeypatch.setattr(services, "record", spy_record)
    monkeypatch.setattr(QuerySet, "select_for_update", spy_sfu)
    monkeypatch.setattr(services.transaction, "atomic", spy_atomic)
    done = services.escalate_due(t0 + timedelta(days=8))
    monkeypatch.undo()
    assert len(done) == 2
    # `atomic` is patched module-wide, so record's own (nested) blocks appear too: only the
    # outermost blocks are transactions here.
    transactions, depth = [], 0
    for step in log:
        if step == "begin":
            depth += 1
            if depth == 1:
                transactions.append([])
        elif step == "end":
            depth -= 1
        else:
            transactions[-1].append(step)
    assert transactions == [["lock", "record"], ["lock", "record"]]
