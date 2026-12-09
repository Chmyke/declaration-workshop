"""Synthetic population: participants with an opinion, ideas with a polarity, honest ratings."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from bridging.types import HELPFUL, NOT_HELPFUL, SOMEWHAT, Rating

SOMEWHAT_SHARE = 0.3
OPINION_WEIGHT = 0.5


@dataclass(frozen=True)
class Participant:
    id: str
    opinion: float  # in [-1, 1]


@dataclass(frozen=True)
class Idea:
    id: str
    polarity: float  # in [-1, 1]; 0 = transversal
    quality: float  # in [0, 1]; base probability of "helpful"


def make_population(
    n_participants: int,
    camps: tuple[float, ...] = (-1.0, 1.0),
    spread: float = 0.2,
    seed: int = 0,
) -> list[Participant]:
    """Assign participants to camps round-robin; opinion = camp + N(0, spread), clipped."""
    rng = np.random.default_rng(seed)
    noise = rng.normal(0.0, spread, size=n_participants)
    return [
        Participant(f"p{i:03d}", float(np.clip(camps[i % len(camps)] + noise[i], -1.0, 1.0)))
        for i in range(n_participants)
    ]


def standard_ideas() -> list[Idea]:
    """3 transversal, 3 left, 3 right and 3 weak ideas."""
    ideas = []
    for prefix, polarity, quality in (
        ("bridge", 0.0, 0.8),
        ("left", -1.0, 0.5),
        ("right", 1.0, 0.5),
        ("weak", 0.0, 0.15),
    ):
        ideas.extend(Idea(f"{prefix}-{k}", polarity, quality) for k in (1, 2, 3))
    return ideas


def honest_ratings(
    participants: Sequence[Participant],
    ideas: Sequence[Idea],
    ratings_per_participant: int,
    seed: int,
) -> list[Rating]:
    """Each participant rates a random sample of ideas according to their opinion.

    Draw order from one rng: for each participant in order, first the sample of idea
    indices (without replacement), then one uniform u and one uniform v per sampled
    idea, in sample order. u < p gives HELPFUL; otherwise v < 0.3 gives SOMEWHAT,
    else NOT_HELPFUL.
    """
    rng = np.random.default_rng(seed)
    n = min(ratings_per_participant, len(ideas))
    ratings = []
    for participant in participants:
        picked = rng.choice(len(ideas), size=n, replace=False)
        for index in picked:
            idea = ideas[index]
            p = float(
                np.clip(idea.quality + OPINION_WEIGHT * participant.opinion * idea.polarity, 0, 1)
            )
            u, v = rng.random(2)
            if u < p:
                value = HELPFUL
            elif v < SOMEWHAT_SHARE:
                value = SOMEWHAT
            else:
                value = NOT_HELPFUL
            ratings.append(Rating(participant.id, idea.id, value))
    return ratings
