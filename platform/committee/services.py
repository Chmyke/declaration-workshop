"""Committee decisions: reviews, quorum votes, motivated responses, adoption, arbitration.

Every decision is public, motivated and signed by the members who voted. Adoption is the one
place where the declaration text changes, so it runs in a single transaction under a lock on
the article row."""

from accounts.services import can_write
from amendments.models import Amendment
from debate.models import Reformulation
from debate.services import decider_of, target_author
from declaration.models import Article, ArticleVersion
from declaration.services import current_version
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext as _
from journal.services import record

from .models import (
    Adoption,
    Arbitration,
    ArbitrationVote,
    CommitteeVote,
    MotivatedResponse,
    Review,
)
from .rules import StaleAmendment, tally
from .signals import amendment_adopted

TARGETED_KINDS = (Amendment.MODIFY, Amendment.DELETE, Amendment.MOVE)
KEY_MAX_LENGTH = 40


def _require_committee(user) -> None:
    if not (can_write(user) and user.is_committee):
        raise PermissionDenied


def _require_motivation(motivation: str) -> None:
    if not (motivation or "").strip():
        raise ValidationError(_("A motivation is required."))


def adoption_for(version: ArticleVersion) -> Adoption | None:
    """The adoption that created `version`, or None (e.g. a version made outside the workshop)."""
    return Adoption.objects.select_related("amendment", "response").filter(version=version).first()


# Reviews


def open_review(amendment: Amendment, member) -> Review:
    _require_committee(member)
    with transaction.atomic():
        amendment = Amendment.objects.select_for_update().get(pk=amendment.pk)
        if amendment.state != Amendment.OPEN:
            raise ValidationError(_("Only an open amendment can be reviewed."))
        review = Review.objects.create(amendment=amendment, opened_by=member)
        amendment.state = Amendment.UNDER_REVIEW
        amendment.save(update_fields=["state"])
        record(
            "committee.review_opened",
            member,
            {"amendment": amendment.pk, "review": review.pk},
        )
    return review


def cast_vote(review: Review, member, approve: bool) -> CommitteeVote:
    _require_committee(member)
    try:
        with transaction.atomic():
            review = (
                Review.objects.select_for_update().select_related("amendment").get(pk=review.pk)
            )
            if not review.is_open:
                raise ValidationError(_("This review is closed."))
            if member.pk == review.amendment.author_id:
                raise PermissionDenied
            vote = CommitteeVote.objects.create(review=review, member=member, approve=approve)
            record(
                "committee.voted",
                member,
                {"review": review.pk, "amendment": review.amendment_id, "approve": bool(approve)},
            )
    except IntegrityError:
        raise ValidationError(_("You have already voted on this review.")) from None
    return vote


def _free_key(title: str) -> Article:
    """Create the Article for a new proposal, with a key unique among articles."""
    base = slugify(title)[:KEY_MAX_LENGTH].strip("-") or "article"
    suffix = 1
    while True:
        key = base if suffix == 1 else f"{base}-{suffix}"
        try:
            with transaction.atomic():
                return Article.objects.create(key=key)
        except IntegrityError:
            suffix += 1


def _next_version(article, version: ArticleVersion, **changes) -> ArticleVersion:
    fields = {
        "position": version.position,
        "title": version.title,
        "body": version.body,
        "is_deleted": version.is_deleted,
        **changes,
    }
    return ArticleVersion.objects.create(article=article, number=version.number + 1, **fields)


def _apply(amendment: Amendment) -> list[ArticleVersion]:
    """Create the version(s) an adopted amendment calls for."""
    revision = amendment.latest_revision
    kind = amendment.kind
    if kind == Amendment.FOUNDING:
        items = list(amendment.founding_items.all())
        taken = set(
            Article.objects.filter(key__in=[i.key for i in items]).values_list("key", flat=True)
        )
        if taken:
            raise ValidationError(
                _("These articles already exist: %(keys)s") % {"keys": ", ".join(sorted(taken))}
            )
        versions = []
        for item in items:
            article = Article.objects.create(key=item.key)
            versions.append(
                ArticleVersion.objects.create(
                    article=article,
                    number=1,
                    position=item.position,
                    title=item.title,
                    body=item.body,
                )
            )
        return versions
    if kind == Amendment.CREATE:
        article = _free_key(revision.proposed_title)
        return [
            ArticleVersion.objects.create(
                article=article,
                number=1,
                position=revision.proposed_position,
                title=revision.proposed_title,
                body=revision.proposed_body,
            )
        ]
    target = amendment.target_version
    article = target.article
    if kind == Amendment.MODIFY:
        changes = {"title": revision.proposed_title, "body": revision.proposed_body}
    elif kind == Amendment.DELETE:
        changes = {"is_deleted": True}
    else:
        changes = {"position": revision.proposed_position}
    return [_next_version(article, target, **changes)]


def _cancel_review(review: Review, member, reason: str) -> None:
    review.closed_at = timezone.now()
    review.save(update_fields=["closed_at"])
    record(
        "committee.review_cancelled",
        member,
        {"review": review.pk, "amendment": review.amendment_id, "reason": reason},
    )


def _flag_outdated(article: Article, new_version: ArticleVersion, member) -> None:
    """After `new_version` became current, amendments aimed at an older version need an update;
    their open reviews are cancelled."""
    others = (
        Amendment.objects.select_for_update()
        .filter(
            target_version__article=article,
            state__in=(Amendment.OPEN, Amendment.UNDER_REVIEW),
        )
        .exclude(target_version=new_version)
    )
    for other in others:
        for review in Review.objects.select_for_update().filter(
            amendment=other, closed_at__isnull=True
        ):
            _cancel_review(review, member, "outdated")
        other.state = Amendment.NEEDS_UPDATE
        other.save(update_fields=["state"])


def close_review(review: Review, member, motivation: str) -> MotivatedResponse:
    """Tally the votes and publish the motivated response; an adoption changes the text.

    Raises QuorumNotReached below 3 votes (nothing changes) and StaleAmendment when the
    amendment targets a version that is no longer current (it becomes `needs_update`, its
    review is cancelled, and that outcome is committed before the exception is raised)."""
    _require_committee(member)
    _require_motivation(motivation)
    stale = False
    response = None
    with transaction.atomic():
        review = Review.objects.select_related("amendment__target_version").get(pk=review.pk)
        target = review.amendment.target_version
        # Lock order: article, amendment, review.
        article = Article.objects.select_for_update().get(pk=target.article_id) if target else None
        amendment = Amendment.objects.select_for_update().get(pk=review.amendment_id)
        review = Review.objects.select_for_update().get(pk=review.pk)
        if member.pk == amendment.author_id:
            raise PermissionDenied
        if not review.is_open and amendment.state == Amendment.NEEDS_UPDATE:
            # Cancelled by an adoption that landed first: same outcome as detecting it here.
            stale = True
        elif not review.is_open:
            raise ValidationError(_("This review is closed."))
        elif amendment.state != Amendment.UNDER_REVIEW:
            raise ValidationError(_("This amendment is no longer under review."))
        elif amendment.kind in TARGETED_KINDS and (
            current_version(article).pk != amendment.target_version_id
        ):
            amendment.state = Amendment.NEEDS_UPDATE
            amendment.save(update_fields=["state"])
            _cancel_review(review, member, "stale")
            stale = True
        else:
            votes = list(review.votes.select_related("member"))
            adopted = tally([vote.approve for vote in votes])
            response = MotivatedResponse.objects.create(
                review=review,
                decision=MotivatedResponse.ADOPTED if adopted else MotivatedResponse.REJECTED,
                motivation=motivation,
            )
            response.signatories.set([vote.member for vote in votes])
            review.closed_at = timezone.now()
            review.save(update_fields=["closed_at"])
            approvals = sum(1 for vote in votes if vote.approve)
            payload = {
                "amendment": amendment.pk,
                "review": review.pk,
                "response": response.pk,
                "approvals": approvals,
                "rejections": len(votes) - approvals,
            }
            if adopted:
                versions = _apply(amendment)
                for version in versions:
                    Adoption.objects.create(amendment=amendment, version=version, response=response)
                amendment.state = Amendment.ADOPTED
                amendment.save(update_fields=["state"])
                if article is not None:
                    _flag_outdated(article, versions[0], member)
                record(
                    "committee.adopted",
                    member,
                    {**payload, "versions": [version.pk for version in versions]},
                )
                transaction.on_commit(
                    lambda: amendment_adopted.send(sender=Amendment, amendment_id=amendment.pk)
                )
            else:
                amendment.state = Amendment.REJECTED
                amendment.save(update_fields=["state"])
                record("committee.rejected", member, payload)
    if stale:
        raise StaleAmendment(_("The amendment targets a version that is no longer current."))
    return response


# Arbitration of escalated reformulations


def recused_pks(reformulation: Reformulation) -> set[int]:
    """The contester and whoever answers for the contested text do not arbitrate."""
    target = reformulation.target
    decider = decider_of(target)
    pks = {reformulation.contester_id, target_author(target).pk}
    if decider is not None:
        pks.add(decider.pk)
    return pks


def _require_arbiter(reformulation: Reformulation, member) -> None:
    _require_committee(member)
    if member.pk in recused_pks(reformulation):
        raise PermissionDenied


def cast_arbitration_vote(reformulation: Reformulation, member, uphold: bool) -> ArbitrationVote:
    _require_arbiter(reformulation, member)
    try:
        with transaction.atomic():
            reformulation = Reformulation.objects.select_for_update().get(pk=reformulation.pk)
            if reformulation.state != Reformulation.ESCALATED:
                raise ValidationError(_("This reformulation is not awaiting arbitration."))
            vote = ArbitrationVote.objects.create(
                reformulation=reformulation, member=member, uphold=uphold
            )
            record(
                "committee.arbitration_voted",
                member,
                {"reformulation": reformulation.pk, "uphold": bool(uphold)},
            )
    except IntegrityError:
        raise ValidationError(_("You have already voted on this arbitration.")) from None
    return vote


def arbitrate(
    reformulation: Reformulation, members_votes: dict, motivation: str, actor=None
) -> Arbitration:
    """Tally `members_votes` (member -> uphold) with the review rules; quorum 3, strict
    majority upholds, a tie overrules."""
    _require_motivation(motivation)
    for member in members_votes:
        _require_arbiter(reformulation, member)
    upheld = tally(list(members_votes.values()))
    with transaction.atomic():
        reformulation = Reformulation.objects.select_for_update().get(pk=reformulation.pk)
        if reformulation.state != Reformulation.ESCALATED:
            raise ValidationError(_("This reformulation is not awaiting arbitration."))
        arbitration = Arbitration.objects.create(
            reformulation=reformulation,
            decision=Arbitration.UPHELD if upheld else Arbitration.OVERRULED,
            motivation=motivation,
        )
        arbitration.signatories.set(list(members_votes))
        reformulation.state = Reformulation.UPHELD if upheld else Reformulation.OVERRULED
        reformulation.decided_at = timezone.now()
        reformulation.save(update_fields=["state", "decided_at"])
        record(
            "committee.arbitrated",
            actor,
            {
                "reformulation": reformulation.pk,
                "decision": arbitration.decision,
                "approvals": sum(1 for uphold in members_votes.values() if uphold),
                "votes": len(members_votes),
            },
        )
    return arbitration


def close_arbitration(reformulation: Reformulation, member, motivation: str) -> Arbitration:
    _require_arbiter(reformulation, member)
    votes = {
        vote.member: vote.uphold
        for vote in ArbitrationVote.objects.filter(reformulation=reformulation).select_related(
            "member"
        )
    }
    return arbitrate(reformulation, votes, motivation, actor=member)
