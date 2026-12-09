import numpy as np
from bridging.model import fit
from bridging.scoring import score
from bridging.types import HELPFUL, NOT_HELPFUL, SOMEWHAT, Rating

PER_CAMP = 50


def background(seed: int = 1) -> list[Rating]:
    """Two camps of 50 raters; each loves its own items and rejects the other's, with noise."""
    rng = np.random.default_rng(seed)
    ratings = []
    for camp, other in (("a", "b"), ("b", "a")):
        for k in range(PER_CAMP):
            for j in range(10):
                for item_camp, base in ((camp, HELPFUL), (other, NOT_HELPFUL)):
                    if rng.random() < 0.8:
                        value = base if rng.random() < 0.9 else 1.0 - base
                        ratings.append(Rating(f"{camp}{k}", f"{item_camp}-item{j}", value))
    return ratings


def rated_by(raters: list[str], item: str, value: float) -> list[Rating]:
    return [Rating(r, item, value) for r in raters]


def camp(name: str, count: int = PER_CAMP) -> list[str]:
    return [f"{name}{k}" for k in range(count)]


def test_item_helpful_to_both_camps_is_bridging():
    ratings = background() + rated_by(camp("a", 25) + camp("b", 25), "bridge", HELPFUL)
    result = score(ratings)["bridge"]
    assert result.n_ratings == 50
    assert result.intercept >= 0.30
    assert abs(result.factor) < 0.50
    assert result.status == "bridging"
    assert sorted(result.helpful_by_side) == [25, 25]


def test_item_helpful_to_one_camp_only_is_not_bridging():
    ratings = (
        background()
        + rated_by(camp("a", 25), "partisan", HELPFUL)
        + rated_by(camp("b", 25), "partisan", NOT_HELPFUL)
    )
    assert score(ratings)["partisan"].status == "not_bridging"


def test_four_ratings_is_insufficient_even_when_all_helpful():
    ratings = background() + rated_by(["a0", "a1", "b0", "b1"], "few", HELPFUL)
    result = score(ratings)["few"]
    assert result.n_ratings == 4
    assert result.status == "insufficient_data"


def test_exactly_five_ratings_is_eligible():
    ratings = background() + rated_by(["a0", "a1", "a2", "b0", "b1"], "five", HELPFUL)
    result = score(ratings)["five"]
    assert result.n_ratings == 5
    assert result.status != "insufficient_data"


def test_duplicates_count_once():
    ratings = background() + rated_by(["a0", "a1", "b0", "b1"], "dup", HELPFUL)
    ratings += rated_by(["a0", "a1"], "dup", HELPFUL)
    result = score(ratings)["dup"]
    assert result.n_ratings == 4
    assert result.status == "insufficient_data"


def test_empty_input_gives_empty_dict():
    assert score([]) == {}


# Pinning each condition of the status rule. The fit does not depend on the
# classification parameters, so thresholds are set relative to the measured values.
RELAXED = {"intercept_threshold": -10.0, "max_abs_factor": 10.0}


def _bridge(a_helpful: int = 25, b_helpful: int = 25):
    """Background plus an item rated helpful by `a_helpful` and `b_helpful` raters of each camp."""
    return background() + rated_by(camp("a", a_helpful) + camp("b", b_helpful), "x", HELPFUL)


def test_intercept_threshold_boundary():
    ratings = _bridge()
    measured = score(ratings)["x"].intercept
    assert score(ratings, intercept_threshold=measured)["x"].status == "bridging"
    assert score(ratings, intercept_threshold=measured + 0.01)["x"].status == "not_bridging"


def test_factor_bound_is_strict():
    ratings = _bridge()
    measured = abs(score(ratings)["x"].factor)
    assert score(ratings, max_abs_factor=measured + 0.01)["x"].status == "bridging"
    assert score(ratings, max_abs_factor=measured)["x"].status == "not_bridging"


def test_guard_needs_both_sides():
    ratings = background() + rated_by(camp("a", 25), "x", HELPFUL)
    ratings += rated_by(camp("b", 25), "x", NOT_HELPFUL)
    result = score(ratings, **RELAXED, min_side_share=0.0)["x"]
    assert min(result.helpful_by_side) == 0
    assert result.status == "not_bridging"


def test_guard_minimum_raters_per_side():
    ratings = _bridge(a_helpful=25, b_helpful=3)
    smaller = min(score(ratings)["x"].helpful_by_side)
    assert smaller == 3
    relaxed = {**RELAXED, "min_side_share": 0.0}
    assert score(ratings, **{**relaxed, "min_helpful_per_side": 3})["x"].status == "bridging"
    assert score(ratings, **{**relaxed, "min_helpful_per_side": 4})["x"].status == "not_bridging"


def test_guard_minimum_share_of_smaller_side():
    ratings = _bridge(a_helpful=25, b_helpful=5)
    negative, positive = score(ratings)["x"].helpful_by_side
    share = min(negative, positive) / (negative + positive)
    assert 0.1 < share < 0.2
    relaxed = {**RELAXED, "min_helpful_per_side": 2}
    assert score(ratings, **relaxed, min_side_share=share)["x"].status == "bridging"
    assert score(ratings, **relaxed, min_side_share=share + 0.01)["x"].status == "not_bridging"


def test_side_factor_cutoff_excludes_near_zero_raters():
    ratings = _bridge()
    result = score(ratings, **RELAXED, side_factor_cutoff=10.0)["x"]
    assert result.helpful_by_side == (0, 0)
    assert result.status == "not_bridging"


def test_only_the_last_rating_decides_who_is_helpful():
    ratings = _bridge()
    assert sum(score(ratings)["x"].helpful_by_side) == 50
    ratings += rated_by(["a0"], "x", NOT_HELPFUL)
    assert sum(score(ratings)["x"].helpful_by_side) == 49


def test_somewhat_raters_are_on_no_side():
    ratings = background() + rated_by(camp("a", 25) + camp("b", 25), "x", SOMEWHAT)
    result = score(ratings, **RELAXED)["x"]
    assert result.helpful_by_side == (0, 0)
    assert result.status == "not_bridging"


def test_rater_exactly_at_the_cutoff_counts_on_its_side():
    ratings = _bridge()
    factors = fit(ratings, seed=0).rater_factors
    helpful = camp("a", 25) + camp("b", 25)
    for sign, index in ((1, 1), (-1, 0)):
        edge = min(f for f in (sign * factors[r] for r in helpful) if f > 0.01)
        at_cutoff = score(ratings, side_factor_cutoff=edge)["x"].helpful_by_side[index]
        above = score(ratings, side_factor_cutoff=edge + 1e-9)["x"].helpful_by_side[index]
        assert at_cutoff == above + 1
