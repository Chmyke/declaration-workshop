"""Tunable constants of the mandatory-reformulation rule."""

from datetime import timedelta

# A pending reformulation older than this is escalated to the committee.
REFORMULATION_TIMEOUT = timedelta(days=7)
# This many refused reformulations on one target also escalate to the committee.
MAX_REFUSALS = 3
