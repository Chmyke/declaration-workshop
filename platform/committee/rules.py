"""Decision rules of the committee: quorum and majority."""

# Minimum number of votes for a decision to be valid.
QUORUM = 3


class QuorumNotReached(Exception):
    """Fewer than QUORUM votes were cast."""


class StaleAmendment(Exception):
    """The amendment no longer applies to the current text and needs an update."""


def tally(approvals: list[bool]) -> bool:
    """True iff approvals strictly outnumber rejections; a tie is a rejection."""
    if len(approvals) < QUORUM:
        raise QuorumNotReached(f"At least {QUORUM} votes are required.")
    yes = sum(1 for approved in approvals if approved)
    return yes > len(approvals) - yes
