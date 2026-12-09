import numpy as np
from bridging.scoring import score
from bridging.types import HELPFUL, NOT_HELPFUL, Rating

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
    assert result.intercept >= 0.40
    assert abs(result.factor) < 0.50
    assert result.status == "bridging"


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
