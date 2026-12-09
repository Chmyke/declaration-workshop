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
