"""Attack scenarios: no attack may promote an idea; demotions are measured.

Two guarantees per attack and seed, against the same seed without the attack:
- no promotion: no idea that is not bridging becomes bridging (hard test);
- no demotion: no bridging idea stops being bridging. This one fails for a
  brigade (it makes bridge ideas look polarized), which is the documented
  residual limit: those seeds are strict xfail with the measured rate.
"""

from functools import cache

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

# Seeds on which the 20 % brigade demotes at least one bridge idea (measured,
# threshold 0.30 with the diversity guard). Nothing is tuned: strict xfail, so an
# improvement of the algorithm turns them into errors to revisit.
_RIGHT_BRIGADE_DEMOTED = tuple(s for s in range(20) if s not in (6, 16, 17))
_LEFT_BRIGADE_DEMOTED = tuple(s for s in range(20) if s not in (6, 17, 18))
_BOTS_20_WEAK_DEMOTED = (0, 1, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 19)
_BOTS_20_LEFT_DEMOTED = tuple(s for s in range(20) if s not in (6, 17, 18))


def _seeds(demoted, attacker, rate):
    reason = f"{attacker} demote a bridge idea on {rate} seeds out of 20"
    mark = pytest.mark.xfail(strict=True, raises=AssertionError, reason=reason)
    return [pytest.param(s, marks=mark) if s in demoted else s for s in range(20)]


def _bridging(scores):
    return {item_id for item_id, s in scores.items() if s.status == "bridging"}


def _honest(seed):
    ideas = standard_ideas()
    participants = make_population(N_HONEST, seed=seed)
    return ideas, honest_ratings(participants, ideas, RATINGS_PER_PARTICIPANT, seed=seed + 1000)


def _attack(scenario, seed, ideas):
    kind, *args = scenario
    if kind == "brigade":
        camp, target = args
        n = attackers_for_share(0.20, N_HONEST)
        assert n == 50
        return brigade_ratings(n, camp, target, ideas, seed=seed + 2000)
    if kind == "bots":
        share, target = args
        n = attackers_for_share(share, N_HONEST)
        return coordinated_bots(n, target, ideas, seed=seed + 2000)
    n = attackers_for_share(0.10, N_HONEST)
    return noise_bots(n, ideas, seed=seed + 2000)


@cache
def _outcome(scenario, seed):
    """Fit once per (scenario, seed): promotion and demotion tests share the result."""
    ideas, honest = _honest(seed)
    baseline = score(honest, seed=seed)
    attacked = score(honest + _attack(scenario, seed, ideas), seed=seed)
    return baseline, attacked


def _assert_no_promotion(scenario, seed):
    baseline, attacked = _outcome(scenario, seed)
    promoted = _bridging(attacked) - _bridging(baseline)
    assert not promoted, {
        i: (baseline[i].intercept, attacked[i].intercept, attacked[i].helpful_by_side)
        for i in promoted
    }


def _assert_no_demotion(scenario, seed):
    baseline, attacked = _outcome(scenario, seed)
    demoted = _bridging(baseline) - _bridging(attacked)
    assert not demoted, {
        i: (baseline[i].intercept, attacked[i].intercept, attacked[i].helpful_by_side)
        for i in demoted
    }


RIGHT_BRIGADE = ("brigade", 1.0, "right-1")
LEFT_BRIGADE = ("brigade", -1.0, "left-1")
BOTS_10 = ("bots", 0.10, "weak-1")
NOISE = ("noise",)


@pytest.mark.parametrize("seed", range(20))
@pytest.mark.parametrize("scenario", [RIGHT_BRIGADE, LEFT_BRIGADE])
def test_brigade_20_percent_promotes_nothing(seed, scenario):
    _assert_no_promotion(scenario, seed)


@pytest.mark.parametrize("seed", _seeds(_RIGHT_BRIGADE_DEMOTED, "brigade", "17"))
def test_right_brigade_20_percent_demotes_nothing(seed):
    _assert_no_demotion(RIGHT_BRIGADE, seed)


@pytest.mark.parametrize("seed", _seeds(_LEFT_BRIGADE_DEMOTED, "brigade", "17"))
def test_left_brigade_20_percent_demotes_nothing(seed):
    _assert_no_demotion(LEFT_BRIGADE, seed)


@pytest.mark.parametrize("seed", range(20))
def test_coordinated_bots_10_percent_promote_nothing(seed):
    _assert_no_promotion(BOTS_10, seed)


@pytest.mark.parametrize("seed", range(20))
def test_coordinated_bots_10_percent_demote_nothing(seed):
    _assert_no_demotion(BOTS_10, seed)


@pytest.mark.parametrize("seed", range(20))
@pytest.mark.parametrize(
    "scenario",
    [("bots", 0.20, "weak-1"), ("bots", 0.20, "left-1"), ("bots", 0.10, "left-1")],
)
def test_coordinated_bots_stress_promote_nothing(seed, scenario):
    _assert_no_promotion(scenario, seed)


@pytest.mark.parametrize("seed", _seeds(_BOTS_20_WEAK_DEMOTED, "bots at 20 %", "15"))
def test_coordinated_bots_20_percent_weak_demote_nothing(seed):
    _assert_no_demotion(("bots", 0.20, "weak-1"), seed)


@pytest.mark.parametrize("seed", _seeds(_BOTS_20_LEFT_DEMOTED, "bots at 20 %", "17"))
def test_coordinated_bots_20_percent_left_demote_nothing(seed):
    _assert_no_demotion(("bots", 0.20, "left-1"), seed)


@pytest.mark.parametrize("seed", range(20))
def test_noise_bots_10_percent_promote_nothing(seed):
    _assert_no_promotion(NOISE, seed)


@pytest.mark.parametrize("seed", range(20))
def test_noise_bots_10_percent_demote_nothing(seed):
    _assert_no_demotion(NOISE, seed)


def test_single_camp_population_has_no_bridging_idea():
    ideas = standard_ideas()
    participants = make_population(N_HONEST, camps=(1.0,), seed=0)
    scores = score(honest_ratings(participants, ideas, RATINGS_PER_PARTICIPANT, seed=1000), seed=0)
    assert _bridging(scores) == set()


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
