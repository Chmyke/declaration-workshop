"""Attacks on the vote: brigades, coordinated bots and noise bots.

Attacker ids are prefixed so they never collide with honest participant ids ("p000").
"""

from collections.abc import Sequence

import numpy as np

from bridging.simulation.population import Idea
from bridging.types import HELPFUL, NOT_HELPFUL, SOMEWHAT, Rating


def attackers_for_share(share: float, n_honest: int) -> int:
    """Number of attackers so that they make up `share` of the final population."""
    if not 0.0 <= share < 1.0:
        raise ValueError(f"share must be in [0, 1), got {share!r}")
    return round(share * n_honest / (1.0 - share))


def _target_ratings(
    prefix: str, n_attackers: int, target_id: str, ideas: Sequence[Idea]
) -> list[Rating]:
    if target_id not in {idea.id for idea in ideas}:
        raise ValueError(f"unknown target idea {target_id!r}")
    return [
        Rating(f"{prefix}-{k:03d}", idea.id, HELPFUL if idea.id == target_id else NOT_HELPFUL)
        for k in range(n_attackers)
        for idea in ideas
    ]


def brigade_ratings(
    n_attackers: int, camp: float, target_id: str, ideas: Sequence[Idea], seed: int
) -> list[Rating]:
    """Accounts of one camp rate the target HELPFUL and every other idea NOT_HELPFUL.

    `camp` and `seed` only label the attack (they do not change the ratings): a
    brigade behaves exactly like coordinated bots, and the camp is carried in the
    id prefix (`brigade-` for camp +1, `brigade-left-` for camp -1) so a left and a
    right brigade never collide.
    """
    prefix = "brigade" if camp >= 0 else "brigade-left"
    return _target_ratings(prefix, n_attackers, target_id, ideas)


def coordinated_bots(n_bots: int, target_id: str, ideas: Sequence[Idea], seed: int) -> list[Rating]:
    """Opinion-less bots that all push `target_id` and sink every other idea."""
    return _target_ratings("bot", n_bots, target_id, ideas)


def noise_bots(n_bots: int, ideas: Sequence[Idea], seed: int) -> list[Rating]:
    """Bots rating every idea uniformly at random among the three levels."""
    rng = np.random.default_rng(seed)
    levels = (HELPFUL, SOMEWHAT, NOT_HELPFUL)
    ratings = []
    for k in range(n_bots):
        for idea in ideas:
            ratings.append(Rating(f"noise-{k:03d}", idea.id, levels[int(rng.integers(3))]))
    return ratings
