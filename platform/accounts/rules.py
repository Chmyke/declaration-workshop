"""Pure permission rules and constants for accounts."""

from datetime import timedelta

INVITATION_EXPIRY = timedelta(days=14)

KIND_HUMAN = "human"
KIND_AI = "ai"


def can_write(user) -> bool:
    """Authenticated users who accepted the contribution licence may write."""
    return bool(user.is_authenticated and user.licence_accepted_at is not None)


def can_vote_or_support(user) -> bool:
    """Only humans who can write may vote or support."""
    return can_write(user) and user.kind == KIND_HUMAN


def party_pk(user) -> int:
    """The human who answers for `user`: the user themselves, or the responsible human of an
    AI account. Two accounts of one party are one voice."""
    return user.responsible_id if user.kind == KIND_AI else user.pk
