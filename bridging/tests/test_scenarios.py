"""Attack scenarios: no attack may change which ideas are bridging (same seed)."""

import pytest
from bridging.scoring import score
from bridging.simulation.attacks import (
    attackers_for_share,
    brigade_ratings,
    coordinated_bots,
    noise_bots,
)
from bridging.simulation.population import (
    honest_ratings,
    make_population,
    standard_ideas,
)

N_HONEST = 200
RATINGS_PER_PARTICIPANT = 10

# Measured failures (see task-4 report): every flip is a bridge-* idea whose baseline
# intercept sits just above the 0.40 threshold and drops below it under attack. Nothing
# is tuned; these seeds are xfail(strict) so a fix of the algorithm turns them into errors.
_ALL_BUT_1 = tuple(s for s in range(20) if s != 1)
_NOISE_FLIPS = (0, 2, 3, 4, 5, 7, 8, 9, 10, 11, 13, 14, 15, 16, 17, 18)


def _seeds(flipping, rate):
    reason = f"attack flips bridging set on {rate} seeds out of 20 (baseline intercepts near 0.40)"
    mark = pytest.mark.xfail(strict=True, raises=AssertionError, reason=reason)
    return [pytest.param(s, marks=mark) if s in flipping else s for s in range(20)]


def _bridging(scores):
    return {item_id for item_id, s in scores.items() if s.status == "bridging"}


def _honest(seed):
    ideas = standard_ideas()
    participants = make_population(N_HONEST, seed=seed)
    return ideas, honest_ratings(participants, ideas, RATINGS_PER_PARTICIPANT, seed=seed + 1000)


def _assert_nothing_flips(seed, attack_for):
    ideas, honest = _honest(seed)
    baseline = score(honest, seed=seed)
    attacked = score(honest + attack_for(ideas), seed=seed)
    flipped = _bridging(baseline) ^ _bridging(attacked)
    assert not flipped, {
        i: (baseline[i].intercept, baseline[i].factor, attacked[i].intercept, attacked[i].factor)
        for i in flipped
    }


@pytest.mark.parametrize("seed", _seeds(_ALL_BUT_1, "19"))
@pytest.mark.parametrize(("camp", "target"), [(1.0, "right-1"), (-1.0, "left-1")])
def test_brigade_20_percent_flips_nothing(seed, camp, target):
    n = attackers_for_share(0.20, N_HONEST)
    assert n == 50
    _assert_nothing_flips(
        seed, lambda ideas: brigade_ratings(n, camp, target, ideas, seed=seed + 2000)
    )


@pytest.mark.parametrize("seed", _seeds(_ALL_BUT_1, "19"))
def test_coordinated_bots_10_percent_flip_nothing(seed):
    n = attackers_for_share(0.10, N_HONEST)
    assert n == 22
    _assert_nothing_flips(
        seed, lambda ideas: coordinated_bots(n, "weak-1", ideas, seed=seed + 2000)
    )


@pytest.mark.parametrize("seed", _seeds(_NOISE_FLIPS, "16"))
def test_noise_bots_10_percent_flip_nothing(seed):
    n = attackers_for_share(0.10, N_HONEST)
    _assert_nothing_flips(seed, lambda ideas: noise_bots(n, ideas, seed=seed + 2000))


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="single-camp: right-1/2/3 come out bridging (intercept ~0.44-0.46, factor -0.37..-0.44)",
)
def test_single_camp_population_has_no_bridging_idea():
    ideas = standard_ideas()
    participants = make_population(N_HONEST, camps=(1.0,), seed=0)
    scores = score(honest_ratings(participants, ideas, RATINGS_PER_PARTICIPANT, seed=1000), seed=0)
    partisan_bridging = [i for i in _bridging(scores) if i.startswith(("left-", "right-"))]
    assert partisan_bridging == []


def test_attackers_for_share_and_ids():
    ideas = standard_ideas()
    assert attackers_for_share(0.20, 200) == 50
    assert attackers_for_share(0.10, 200) == 22
    ratings = coordinated_bots(2, "weak-1", ideas, seed=0)
    assert len(ratings) == 2 * len(ideas)
    assert {r.rater_id for r in ratings} == {"bot-000", "bot-001"}
    assert {r.value for r in ratings if r.item_id == "weak-1"} == {1.0}
    assert {r.value for r in ratings if r.item_id != "weak-1"} == {0.0}
    assert {r.rater_id[:8] for r in brigade_ratings(1, 1.0, "right-1", ideas, 0)} == {"brigade-"}
    assert {r.value for r in noise_bots(30, ideas, seed=0)} == {0.0, 0.5, 1.0}
