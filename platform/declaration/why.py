"""Why an article version exists: the amendment behind it, the committee decision, the votes.

Everything is read from records that already exist (adoption, motivated response, votes,
journal); nothing is stored for the explanation itself. Handles are read from the accounts as
they are now, so an anonymized account only ever shows its anonymous handle."""

from dataclasses import dataclass

from accounts.models import User
from committee.models import Adoption
from committee.services import conflicted_pks
from journal.models import JournalEntry
from moderation.services import is_masked, masked_notice

from .models import ArticleVersion

# Journal events telling how an amendment became a version (supports and debate excluded:
# they are many, and the amendment page shows them).
DECISION_EVENTS = (
    "amendment.proposed",
    "amendment.revised",
    "amendment.updated",
    "committee.review_opened",
    "committee.voted",
    "committee.review_cancelled",
    "committee.adopted",
)


@dataclass(frozen=True)
class Vote:
    handle: str
    approve: bool


@dataclass(frozen=True)
class VersionWhy:
    amendment_id: int | None
    author: str | None
    rationale: str
    decision: str | None
    motivation: str | None
    votes: list[Vote]
    recused: list[str]
    review_id: int | None
    journal_seqs: list[int]

    @property
    def known(self) -> bool:
        """False for a version created outside the workshop (no adoption on record)."""
        return self.amendment_id is not None


def _unknown() -> VersionWhy:
    return VersionWhy(None, None, "", None, None, [], [], None, [])


def explain_version(version: ArticleVersion) -> VersionWhy:
    """The why of `version`. A masked amendment shows its masking notice, never its text."""
    adoption = (
        Adoption.objects.select_related("amendment__author", "response__review")
        .filter(version=version)
        .first()
    )
    if adoption is None:
        return _unknown()
    amendment = adoption.amendment
    response = adoption.response
    review = response.review
    if is_masked(amendment):
        rationale = masked_notice(amendment)
    else:
        latest = amendment.latest_revision
        rationale = latest.rationale if latest else ""
    cast = list(review.votes.select_related("member"))
    votes = [Vote(vote.member.public_handle, vote.approve) for vote in cast]
    voters = {vote.member_id for vote in cast}
    recused = sorted(
        user.public_handle
        for user in User.objects.filter(
            pk__in=conflicted_pks(amendment), is_committee=True
        ).exclude(pk__in=voters)
    )
    journal_seqs = list(
        JournalEntry.objects.filter(payload__amendment=amendment.pk, event__in=DECISION_EVENTS)
        .order_by("seq")
        .values_list("seq", flat=True)
    )
    return VersionWhy(
        amendment_id=amendment.pk,
        author=amendment.author.public_handle,
        rationale=rationale,
        decision=response.decision,
        motivation=response.motivation,
        votes=votes,
        recused=recused,
        review_id=review.pk,
        journal_seqs=journal_seqs,
    )
