"""Attack scenarios: no attack may promote an idea; demotions are measured.

Two guarantees per attack and seed, against the same seed without the attack:
- no promotion: no idea that is not bridging becomes bridging (hard test);
- no demotion: no bridging idea stops being bridging. This one fails for a
  brigade (it makes bridge ideas look polarized), which is the documented
  residual limit: those seeds are strict xfail with the measured rate.
"""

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


def _seeds(demoted, rate):
    reason = f"brigade demotes a bridge idea on {rate} seeds out of 20"
    mark = pytest.mark.xfail(strict=True, raises=AssertionError, reason=reason)
    return [pytest.param(s, marks=mark) if s in demoted else s for s in range(20)]


def _bridging(scores):
    return {item_id for item_id, s in scores.items() if s.status == "bridging"}


def _honest(seed):
    ideas = standard_ideas()
    participants = make_population(N_HONEST, seed=seed)
    return ideas, honest_ratings(participants, ideas, RATINGS_PER_PARTICIPANT, seed=seed + 1000)


def _compare(seed, attack_for):
    ideas, honest = _honest(seed)
    baseline = score(honest, seed=seed)
    attacked = score(honest + attack_for(ideas), seed=seed)
    return _bridging(baseline), _bridging(attacked), baseline, attacked


def _assert_no_promotion(seed, attack_for):
    before, after, baseline, attacked = _compare(seed, attack_for)
    promoted = after - before
    assert not promoted, {
        i: (baseline[i].intercept, attacked[i].intercept, attacked[i].helpful_by_side)
        for i in promoted
    }


def _assert_no_demotion(seed, attack_for):
    before, after, baseline, attacked = _compare(seed, attack_for)
    demoted = before - after
    assert not demoted, {
        i: (baseline[i].intercept, attacked[i].intercept, attacked[i].helpful_by_side)
        for i in demoted
    }


BRIGADES = [(1.0, "right-1"), (-1.0, "left-1")]


def _brigade(seed, camp, target):
    n = attackers_for_share(0.20, N_HONEST)
    assert n == 50
    return lambda ideas: brigade_ratings(n, camp, target, ideas, seed=seed + 2000)


def _bots(seed, share, target):
    n = attackers_for_share(share, N_HONEST)
    return lambda ideas: coordinated_bots(n, target, ideas, seed=seed + 2000)


def _noise(seed):
    n = attackers_for_share(0.10, N_HONEST)
    return lambda ideas: noise_bots(n, ideas, seed=seed + 2000)


@pytest.mark.parametrize("seed", range(20))
@pytest.mark.parametrize(("camp", "target"), BRIGADES)
def test_brigade_20_percent_promotes_nothing(seed, camp, target):
    _assert_no_promotion(seed, _brigade(seed, camp, target))


@pytest.mark.parametrize("seed", _seeds(_RIGHT_BRIGADE_DEMOTED, "17"))
def test_right_brigade_20_percent_demotes_nothing(seed):
    _assert_no_demotion(seed, _brigade(seed, 1.0, "right-1"))


@pytest.mark.parametrize("seed", _seeds(_LEFT_BRIGADE_DEMOTED, "17"))
def test_left_brigade_20_percent_demotes_nothing(seed):
    _assert_no_demotion(seed, _brigade(seed, -1.0, "left-1"))


@pytest.mark.parametrize("seed", range(20))
def test_coordinated_bots_10_percent_promote_nothing(seed):
    _assert_no_promotion(seed, _bots(seed, 0.10, "weak-1"))


@pytest.mark.parametrize("seed", range(20))
def test_coordinated_bots_10_percent_demote_nothing(seed):
    _assert_no_demotion(seed, _bots(seed, 0.10, "weak-1"))


@pytest.mark.parametrize("seed", range(20))
@pytest.mark.parametrize("share", [0.10, 0.20])
@pytest.mark.parametrize("target", ["weak-1", "left-1"])
def test_coordinated_bots_stress_promote_nothing(seed, share, target):
    _assert_no_promotion(seed, _bots(seed, share, target))


@pytest.mark.parametrize("seed", range(20))
def test_noise_bots_10_percent_promote_nothing(seed):
    _assert_no_promotion(seed, _noise(seed))


@pytest.mark.parametrize("seed", range(20))
def test_noise_bots_10_percent_demote_nothing(seed):
    _assert_no_demotion(seed, _noise(seed))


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
