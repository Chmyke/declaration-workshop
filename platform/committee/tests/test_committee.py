import pytest
from accounts.models import User
from amendments.models import Amendment
from amendments.services import propose_founding
from amendments.tests.factories import make_amendment
from committee import services
from committee.models import Adoption, ArbitrationVote, CommitteeVote, MotivatedResponse, Review
from committee.rules import QUORUM, QuorumNotReached, StaleAmendment, tally
from committee.signals import amendment_adopted
from debate import services as debate_services
from debate.models import Reformulation
from debate.services import can_contest
from debate.tests.factories import make_argument
from declaration.models import Article, ArticleVersion
from declaration.services import current_version
from declaration.tests.factories import make_version
from django.core.exceptions import PermissionDenied, ValidationError
from journal.models import JournalEntry
from journal.services import verify_chain

pytestmark = pytest.mark.django_db


@pytest.fixture
def v1():
    return make_version("a", 1, 1, "A", "old")


@pytest.fixture
def amendment(member, v1):
    return make_amendment(member, v1, title="New A", body="new")


def events():
    return list(JournalEntry.objects.order_by("seq").values_list("event", flat=True))


def decide(amendment, board, votes, motivation="Because."):
    """Open a review, cast `votes` (booleans, in board order) and close it."""
    review = services.open_review(amendment, board[0])
    for member, approve in zip(board, votes, strict=False):
        services.cast_vote(review, member, approve)
    return review, services.close_review(review, board[0], motivation)


# Rules


def test_tally_needs_quorum():
    assert QUORUM == 3
    with pytest.raises(QuorumNotReached):
        tally([True, True])


def test_tally_strict_majority_and_tie():
    assert tally([True, True, False]) is True
    assert tally([True, False, False]) is False
    assert tally([True, True, False, False]) is False


# Opening and voting


def test_open_review_marks_amendment_and_journals(amendment, board):
    review = services.open_review(amendment, board[0])
    amendment.refresh_from_db()
    assert amendment.state == Amendment.UNDER_REVIEW and review.is_open
    assert events()[-1] == "committee.review_opened"
    with pytest.raises(ValidationError):  # no longer open
        services.open_review(amendment, board[1])


def test_open_review_refuses_needs_update_and_non_committee(amendment, board, other):
    with pytest.raises(PermissionDenied):
        services.open_review(amendment, other)
    amendment.state = Amendment.NEEDS_UPDATE
    amendment.save()
    with pytest.raises(ValidationError):
        services.open_review(amendment, board[0])


def test_author_cannot_vote(board, v1):
    committee_author = board[0]
    amendment = make_amendment(committee_author, v1)
    review = services.open_review(amendment, board[1])
    with pytest.raises(PermissionDenied):
        services.cast_vote(review, committee_author, True)
    assert not CommitteeVote.objects.exists()


def test_non_committee_cannot_vote(amendment, board, other):
    review = services.open_review(amendment, board[0])
    with pytest.raises(PermissionDenied):
        services.cast_vote(review, other, True)


def test_one_vote_per_member(amendment, board):
    review = services.open_review(amendment, board[0])
    services.cast_vote(review, board[1], True)
    with pytest.raises(ValidationError):
        services.cast_vote(review, board[1], False)
    assert review.votes.count() == 1


def test_no_vote_on_closed_review(amendment, board):
    review, _ = decide(amendment, board, [True, True, True])
    with pytest.raises(ValidationError):
        services.cast_vote(review, board[4], True)


# Closing


def test_close_without_quorum(amendment, board):
    review = services.open_review(amendment, board[0])
    services.cast_vote(review, board[0], True)
    services.cast_vote(review, board[1], True)
    with pytest.raises(QuorumNotReached):
        services.close_review(review, board[0], "Too early.")
    review.refresh_from_db()
    amendment.refresh_from_db()
    assert review.is_open and amendment.state == Amendment.UNDER_REVIEW
    assert not MotivatedResponse.objects.exists()


def test_close_needs_motivation(amendment, board):
    review = services.open_review(amendment, board[0])
    for member in board[:3]:
        services.cast_vote(review, member, True)
    with pytest.raises(ValidationError):
        services.close_review(review, board[0], "  ")


def test_tie_two_two_is_rejected(amendment, board):
    _, response = decide(amendment, board, [True, True, False, False])
    amendment.refresh_from_db()
    assert response.decision == "rejected" and amendment.state == Amendment.REJECTED
    assert ArticleVersion.objects.count() == 1
    assert events()[-1] == "committee.rejected"


def test_adoption_creates_next_version_linked_to_response(amendment, board, v1):
    review, response = decide(amendment, board, [True, True, False])
    amendment.refresh_from_db()
    new = current_version(v1.article)
    assert response.decision == "adopted" and amendment.state == Amendment.ADOPTED
    assert (new.number, new.title, new.body, new.position) == (2, "New A", "new", 1)
    adoption = services.adoption_for(new)
    assert adoption.amendment == amendment and adoption.response == response
    assert response.review == review
    assert {u.pk for u in response.signatories.all()} == {m.pk for m in board[:3]}
    assert services.adoption_for(v1) is None
    assert events()[-1] == "committee.adopted"
    assert verify_chain() == []


def test_adoption_delete_and_move(member, board, v1):
    move = make_amendment(member, v1, kind="move", position=9)
    decide(move, board, [True, True, True])
    v2 = current_version(v1.article)
    assert (v2.number, v2.position, v2.title, v2.is_deleted) == (2, 9, "A", False)
    delete = make_amendment(member, v2, kind="delete")
    decide(delete, board, [True, True, True])
    v3 = current_version(v1.article)
    assert (v3.number, v3.title, v3.body, v3.is_deleted) == (3, "A", "old", True)


def test_adoption_create_slugifies_and_avoids_collisions(member, board):
    first = make_amendment(member, None, kind="create", title="Right to Rest", body="b", position=2)
    decide(first, board, [True, True, True])
    second = make_amendment(
        member, None, kind="create", title="Right to Rest", body="c", position=3
    )
    decide(second, board, [True, True, True])
    assert Article.objects.filter(key__in=["right-to-rest", "right-to-rest-2"]).count() == 2
    assert Article.objects.get(key="right-to-rest-2").versions.get().number == 1


def test_founding_creates_all_articles(board):
    items = [
        {"key": "one", "position": 1, "title": "One", "body": "1"},
        {"key": "two", "position": 2, "title": "Two", "body": "2"},
    ]
    founding = propose_founding(board[0], items, "Start")
    review = services.open_review(founding, board[1])
    for member in board[1:4]:
        services.cast_vote(review, member, True)
    services.close_review(review, board[1], "Founded.")
    assert sorted(Article.objects.values_list("key", flat=True)) == ["one", "two"]
    assert Adoption.objects.filter(amendment=founding).count() == 2


def test_founding_refused_when_key_exists(board, v1):
    founding = propose_founding(
        board[0], [{"key": "a", "position": 1, "title": "A", "body": "x"}], "Start"
    )
    review = services.open_review(founding, board[1])
    for member in board[1:4]:
        services.cast_vote(review, member, True)
    with pytest.raises(ValidationError):
        services.close_review(review, board[1], "Founded.")
    assert ArticleVersion.objects.count() == 1
    review.refresh_from_db()
    assert review.is_open


def test_author_cannot_close_own_review(board, v1):
    amendment = make_amendment(board[0], v1)
    review = services.open_review(amendment, board[1])
    with pytest.raises(PermissionDenied):
        services.close_review(review, board[0], "Mine.")


def test_other_amendments_on_old_version_need_update(member, other, board, v1, amendment):
    sibling = make_amendment(other, v1, title="Alt", body="alt")
    reviewed_sibling = make_amendment(other, v1, title="Alt2", body="alt2")
    sibling_review = services.open_review(reviewed_sibling, board[4])
    decide(amendment, board, [True, True, True])
    sibling.refresh_from_db()
    reviewed_sibling.refresh_from_db()
    sibling_review.refresh_from_db()
    assert sibling.state == reviewed_sibling.state == Amendment.NEEDS_UPDATE
    assert not sibling_review.is_open and not hasattr(sibling_review, "response")
    assert "committee.review_cancelled" in events()


def test_unrelated_amendment_untouched(member, other, board, v1, amendment):
    elsewhere = make_amendment(other, make_version("z", 1, 5, "Z", "z"))
    decide(amendment, board, [True, True, True])
    elsewhere.refresh_from_db()
    assert elsewhere.state == Amendment.OPEN


def test_two_adoptions_on_same_version(member, other, board, v1, amendment):
    second = make_amendment(other, v1, title="Rival", body="rival")
    first_review = services.open_review(amendment, board[0])
    second_review = services.open_review(second, board[0])
    for review in (first_review, second_review):
        for m in board[:3]:
            services.cast_vote(review, m, True)
    services.close_review(first_review, board[0], "First wins.")
    # The first adoption already flagged the second amendment and cancelled its review.
    second.refresh_from_db()
    assert second.state == Amendment.NEEDS_UPDATE
    with pytest.raises(StaleAmendment):
        services.close_review(second_review, board[0], "Too late.")
    second_review.refresh_from_db()
    assert not second_review.is_open and not MotivatedResponse.objects.filter(review=second_review)
    assert current_version(v1.article).title == "New A"


def test_stale_close_persists_needs_update(member, other, board, v1, amendment):
    """Target version moved on without the flagging step (e.g. a direct import): the close
    itself detects it, commits the state change, then raises."""
    review = services.open_review(amendment, board[0])
    for m in board[:3]:
        services.cast_vote(review, m, True)
    make_version("a", 2, 1, "Imported", "imported")
    with pytest.raises(StaleAmendment):
        services.close_review(review, board[0], "Late.")
    amendment.refresh_from_db()
    review.refresh_from_db()
    assert amendment.state == Amendment.NEEDS_UPDATE and not review.is_open
    assert not MotivatedResponse.objects.exists()
    assert current_version(v1.article).title == "Imported"
    assert "committee.review_cancelled" in events()


def test_signal_sent_on_commit(amendment, board, django_capture_on_commit_callbacks):
    received = []

    def receiver(sender, amendment_id, **kwargs):
        received.append(amendment_id)

    amendment_adopted.connect(receiver)
    try:
        with django_capture_on_commit_callbacks(execute=True):
            decide(amendment, board, [True, True, True])
        assert received == [amendment.pk]
        received.clear()
        other_amendment = make_amendment(amendment.author, current_version(Article.objects.get()))
        with django_capture_on_commit_callbacks(execute=True):
            decide(other_amendment, board, [False, False, False])
        assert received == []  # a rejection exports nothing
    finally:
        amendment_adopted.disconnect(receiver)


# Arbitration


@pytest.fixture
def escalated(member, other, amendment):
    target = make_argument(member, amendment, "pro", "Pro text").latest_revision
    reformulation = debate_services.reformulate(other, target, "restated")
    reformulation.state = Reformulation.ESCALATED
    reformulation.save()
    return reformulation


def test_arbitration_upheld_unlocks_contest(escalated, board):
    for m in board[:3]:
        services.cast_arbitration_vote(escalated, m, True)
    arbitration = services.close_arbitration(escalated, board[0], "Fair restatement.")
    escalated.refresh_from_db()
    assert arbitration.decision == "upheld" and escalated.state == Reformulation.UPHELD
    assert can_contest(escalated.contester, escalated.target)
    assert events()[-1] == "committee.arbitrated"


def test_arbitration_overruled_and_tie(escalated, board):
    for m, uphold in zip(board[:4], [True, True, False, False], strict=True):
        services.cast_arbitration_vote(escalated, m, uphold)
    arbitration = services.close_arbitration(escalated, board[0], "Not faithful.")
    assert arbitration.decision == "overruled"
    assert not can_contest(escalated.contester, escalated.target)


def test_arbitration_quorum_and_state(escalated, board):
    services.cast_arbitration_vote(escalated, board[0], True)
    services.cast_arbitration_vote(escalated, board[1], True)
    with pytest.raises(QuorumNotReached):
        services.close_arbitration(escalated, board[0], "x")
    for m in board[2:4]:
        services.cast_arbitration_vote(escalated, m, True)
    services.close_arbitration(escalated, board[0], "Done.")
    with pytest.raises(ValidationError):
        services.cast_arbitration_vote(escalated, board[4], True)


def test_arbitration_recuses_contester_and_decider(member, other, amendment, board):
    for user in (member, other):
        user.is_committee = True
        user.save()
    target = make_argument(member, amendment, "pro", "P").latest_revision
    reformulation = debate_services.reformulate(other, target, "restated")
    reformulation.state = Reformulation.ESCALATED
    reformulation.save()
    for recused in (member, other):  # author/decider and contester
        with pytest.raises(PermissionDenied):
            services.cast_arbitration_vote(reformulation, recused, True)
    services.cast_arbitration_vote(reformulation, board[0], True)
    with pytest.raises(PermissionDenied):
        services.arbitrate(reformulation, {member: True, board[1]: True, board[2]: True}, "x")
    assert ArbitrationVote.objects.count() == 1


def test_arbitrate_refuses_unescalated(member, other, amendment, board):
    target = make_argument(member, amendment, "pro", "P").latest_revision
    pending = debate_services.reformulate(other, target, "restated")
    with pytest.raises(ValidationError):
        services.arbitrate(pending, {b: True for b in board[:3]}, "x")


# Views


def committee_client(client, user):
    client.force_login(User.objects.get(pk=user.pk))
    return client


def test_dashboard_committee_only(client, board, member, amendment, escalated):
    assert client.get("/committee/").status_code == 403
    client.force_login(member)
    assert client.get("/committee/").status_code == 403
    client.force_login(board[0])
    html = client.get("/committee/").content.decode()
    assert f"/committee/amendments/{amendment.pk}/review/" in html
    assert f"/committee/arbitrations/{escalated.pk}/" in html


def test_non_committee_post_vote_is_403(client, member, amendment, board):
    review = services.open_review(amendment, board[0])
    client.force_login(member)
    assert client.post(f"/committee/reviews/{review.pk}/vote/", {"approve": "1"}).status_code == 403
    assert (
        client.post(f"/committee/reviews/{review.pk}/close/", {"motivation": "x"}).status_code
        == 403
    )
    assert not CommitteeVote.objects.exists()


def test_vote_and_close_through_views(client, amendment, board):
    client.force_login(board[0])
    response = client.post(f"/committee/amendments/{amendment.pk}/review/")
    review = Review.objects.get()
    assert response.status_code == 302 and response.url == f"/committee/reviews/{review.pk}/"
    for m in board[:3]:
        client.force_login(m)
        assert (
            client.post(f"/committee/reviews/{review.pk}/vote/", {"approve": "1"}).status_code
            == 302
        )
    client.post(f"/committee/reviews/{review.pk}/close/", {"motivation": "Sound."})
    assert MotivatedResponse.objects.get().decision == "adopted"


def test_close_without_quorum_shows_error(client, amendment, board):
    review = services.open_review(amendment, board[0])
    client.force_login(board[0])
    client.post(f"/committee/reviews/{review.pk}/close/", {"motivation": "x"})
    html = client.get(f"/committee/reviews/{review.pk}/").content.decode()
    assert 'role="alert"' in html


def test_response_and_votes_public(client, amendment, board):
    review, _ = decide(amendment, board, [True, True, False], "Public reasons.")
    html = client.get(f"/committee/reviews/{review.pk}/").content.decode()
    assert "Public reasons." in html and "adopted" in html
    assert "c1: approve" in html and "c3: reject" in html
    assert "<form" not in html.split("</header>")[1]


def test_history_links_adopted_version(client, amendment, board, v1):
    review, _ = decide(amendment, board, [True, True, True])
    html = client.get("/articles/a/").content.decode()
    assert f"/amendments/{amendment.pk}/" in html
    assert f"/committee/reviews/{review.pk}/" in html


def test_arbitration_views(client, escalated, board, member):
    assert client.get(f"/committee/arbitrations/{escalated.pk}/").status_code == 200
    client.force_login(member)
    assert (
        client.post(f"/committee/arbitrations/{escalated.pk}/vote/", {"uphold": "1"}).status_code
        == 403
    )
    for m in board[:3]:
        client.force_login(m)
        client.post(f"/committee/arbitrations/{escalated.pk}/vote/", {"uphold": "1"})
    client.post(f"/committee/arbitrations/{escalated.pk}/close/", {"motivation": "Ok."})
    escalated.refresh_from_db()
    assert escalated.state == Reformulation.UPHELD


# Fix round 1


def test_flag_outdated_locks_before_journal(member, other, board, v1, amendment, monkeypatch):
    """No row lock may be requested after the first journal write of a transaction."""
    from django.db.models.query import QuerySet

    for i in range(2):
        sibling = make_amendment(other, v1, title=f"S{i}", body="s")
        services.open_review(sibling, board[4])
    log = []
    real_record = services.record
    real_sfu = QuerySet.select_for_update

    def spy_record(event, *args, **kwargs):
        log.append("record")
        return real_record(event, *args, **kwargs)

    def spy_sfu(self, *args, **kwargs):
        if self.model.__name__ != "JournalHead":  # record's own lock is the one we protect
            log.append("lock")
        return real_sfu(self, *args, **kwargs)

    review = services.open_review(amendment, board[0])
    for m in board[:3]:
        services.cast_vote(review, m, True)
    monkeypatch.setattr(services, "record", spy_record)
    monkeypatch.setattr(QuerySet, "select_for_update", spy_sfu)
    services.close_review(review, board[0], "Adopt.")
    assert "record" in log
    assert "lock" not in log[log.index("record") :]


def test_withdrawn_amendment_blocks_votes_and_cancels_on_close(amendment, board):
    review = services.open_review(amendment, board[0])
    services.cast_vote(review, board[0], True)
    # Safety net: a withdrawal that bypassed the signal (e.g. a direct state change).
    Amendment.objects.filter(pk=amendment.pk).update(state=Amendment.WITHDRAWN)
    with pytest.raises(ValidationError):
        services.cast_vote(review, board[1], True)
    with pytest.raises(ValidationError):
        services.close_review(review, board[0], "Withdrawn.")
    review.refresh_from_db()
    assert not review.is_open
    assert events()[-1] == "committee.review_cancelled"
    assert not MotivatedResponse.objects.exists()


def test_ai_committee_account_cannot_decide(amendment, board, member, v1):
    from accounts.services import create_ai_account

    ai = create_ai_account(board[0], "Claude", "5", member, "claude-5")
    ai.is_committee = True
    ai.save()
    with pytest.raises(PermissionDenied):
        services.open_review(amendment, ai)
    review = services.open_review(amendment, board[0])
    with pytest.raises(PermissionDenied):
        services.cast_vote(review, ai, True)
    with pytest.raises(PermissionDenied):
        services.close_review(review, ai, "x")


def test_ai_committee_account_gets_403(client, amendment, board, member):
    from accounts.services import create_ai_account

    ai = create_ai_account(board[0], "Claude", "5", member, "claude-5")
    ai.is_committee = True
    ai.save()
    client.force_login(ai)
    assert client.get("/committee/").status_code == 403


def test_close_arbitration_locks_reformulation_before_reading_votes(escalated, board, monkeypatch):
    from committee.models import ArbitrationVote as AV
    from django.db.models.query import QuerySet

    for m in board[:3]:
        services.cast_arbitration_vote(escalated, m, True)
    log = []
    real_sfu = QuerySet.select_for_update
    real_filter = AV.objects.__class__.filter

    def spy_sfu(self, *a, **k):
        if self.model is Reformulation:
            log.append("lock")
        return real_sfu(self, *a, **k)

    def spy_filter(self, *a, **k):
        if self.model is AV:
            log.append("votes")
        return real_filter(self, *a, **k)

    monkeypatch.setattr(QuerySet, "select_for_update", spy_sfu)
    monkeypatch.setattr(AV.objects.__class__, "filter", spy_filter)
    services.close_arbitration(escalated, board[0], "Ok.")
    assert log.index("lock") < log.index("votes")


def test_signatories_cannot_change_afterwards(amendment, board, escalated):
    from core.immutable import ImmutableError
    from django.db import transaction

    _, response = decide(amendment, board, [True, True, True])
    with pytest.raises(ImmutableError), transaction.atomic():
        response.signatories.add(board[4])
    with pytest.raises(ImmutableError), transaction.atomic():
        response.signatories.clear()
    with pytest.raises(ImmutableError), transaction.atomic():
        response.signatories.remove(board[0])
    for m in board[:3]:
        services.cast_arbitration_vote(escalated, m, True)
    arbitration = services.close_arbitration(escalated, board[0], "Ok.")
    with pytest.raises(ImmutableError), transaction.atomic():
        arbitration.signatories.add(board[4])
    with pytest.raises(ImmutableError), transaction.atomic():
        arbitration.signatories.clear()
    assert response.signatories.count() == 3


def test_responsible_of_ai_author_is_recused(member, board, v1):
    from accounts.services import create_ai_account

    ai = create_ai_account(board[0], "Claude", "5", member, "claude-5")
    member.is_committee = True
    member.save()
    amendment = make_amendment(ai, v1)
    review = services.open_review(amendment, board[0])
    with pytest.raises(PermissionDenied):
        services.cast_vote(review, member, True)
    for m in board[:3]:
        services.cast_vote(review, m, True)
    with pytest.raises(PermissionDenied):
        services.close_review(review, member, "Mine.")


def test_arbitration_recuses_responsible_of_ai_author(member, other, board, amendment):
    from accounts.services import create_ai_account

    ai = create_ai_account(board[0], "Claude", "5", member, "claude-5")
    target = make_argument(ai, amendment, "pro", "P").latest_revision
    reformulation = debate_services.reformulate(other, target, "restated")
    reformulation.state = Reformulation.ESCALATED
    reformulation.save()
    member.is_committee = True
    member.save()
    with pytest.raises(PermissionDenied):
        services.cast_arbitration_vote(reformulation, member, True)


# Fix round 2


def test_withdrawal_cancels_open_review_and_leaves_dashboard(client, amendment, board):
    from amendments.services import withdraw

    review = services.open_review(amendment, board[0])
    withdraw(amendment, amendment.author)
    review.refresh_from_db()
    assert not review.is_open
    assert events()[-2:] == ["committee.review_cancelled", "amendment.withdrawn"]
    client.force_login(board[0])
    html = client.get("/committee/").content.decode()
    assert f"/committee/reviews/{review.pk}/" not in html


def test_vote_on_withdrawn_says_not_under_review(amendment, board):
    review = services.open_review(amendment, board[0])
    # Simulate a withdrawal that did not cancel the review (safety net path).
    Amendment.objects.filter(pk=amendment.pk).update(state=Amendment.WITHDRAWN)
    with pytest.raises(ValidationError) as exc:
        services.cast_vote(review, board[1], True)
    assert "no longer under review" in str(exc.value)


def test_ai_committee_account_sees_no_forms(client, amendment, board, member, escalated):
    from accounts.services import create_ai_account

    ai = create_ai_account(board[0], "Claude", "5", member, "claude-5")
    ai.is_committee = True
    ai.save()
    review = services.open_review(amendment, board[0])
    client.force_login(ai)
    assert (
        "<form"
        not in client.get(f"/committee/reviews/{review.pk}/").content.decode().split("</header>")[1]
    )
    assert (
        "<form"
        not in client.get(f"/committee/arbitrations/{escalated.pk}/")
        .content.decode()
        .split("</header>")[1]
    )


# Final review


def test_arbitration_voter_who_left_the_committee_does_not_block_close(escalated, board):
    for m in board[:3]:
        services.cast_arbitration_vote(escalated, m, True)
    board[1].is_committee = False
    board[1].save()
    arbitration = services.close_arbitration(escalated, board[0], "Fair restatement.")
    assert arbitration.decision == "upheld"
    assert set(arbitration.signatories.all()) == set(board[:3])


@pytest.mark.parametrize(
    "model_name, act",
    [
        (
            "CommitteeVote",
            lambda amendment, escalated, board: services.cast_vote(
                services.open_review(amendment, board[0]), board[0], True
            ),
        ),
        (
            "ArbitrationVote",
            lambda amendment, escalated, board: services.cast_arbitration_vote(
                escalated, board[0], True
            ),
        ),
    ],
)
def test_unrelated_integrity_error_on_vote_is_not_masked(
    model_name, act, amendment, escalated, board, monkeypatch
):
    from committee import models as committee_models
    from django.db import IntegrityError

    def boom(*args, **kwargs):
        raise IntegrityError("unrelated")

    monkeypatch.setattr(getattr(committee_models, model_name).objects, "create", boom)
    with pytest.raises(IntegrityError):
        act(amendment, escalated, board)


def test_joined_row_locks_only_lock_their_own_table(other, board, v1, amendment, monkeypatch):
    """On PostgreSQL, FOR UPDATE on a joined query also locks the joined rows (authors, article
    versions) unless restricted with `of=("self",)`."""
    from django.db.models.sql.compiler import SQLCompiler

    sibling = make_amendment(other, v1, title="S", body="s")
    services.open_review(sibling, board[4])
    unrestricted = []
    real_as_sql = SQLCompiler.as_sql

    def spy_as_sql(self, *args, **kwargs):
        sql, params = real_as_sql(self, *args, **kwargs)
        query = self.query
        if query.select_for_update and " JOIN " in sql and not query.select_for_update_of:
            unrestricted.append(query.model.__name__)
        return sql, params

    monkeypatch.setattr(SQLCompiler, "as_sql", spy_as_sql)
    decide(amendment, board, [True, True, True])
    assert unrestricted == []
