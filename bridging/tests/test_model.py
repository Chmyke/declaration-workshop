import pytest
from bridging.model import fit
from bridging.types import HELPFUL, NOT_HELPFUL, SOMEWHAT, Rating


def two_camp_ratings(per_camp: int = 10, partisan_items: int = 6) -> list[Rating]:
    """Camp A loves a-items and rejects b-items; camp B the opposite."""
    ratings = []
    for camp, own, other in (("a", "a", "b"), ("b", "b", "a")):
        for k in range(per_camp):
            rater = f"{camp}{k}"
            for j in range(partisan_items):
                ratings.append(Rating(rater, f"{own}-item{j}", HELPFUL))
                ratings.append(Rating(rater, f"{other}-item{j}", NOT_HELPFUL))
    return ratings


def test_empty_input_gives_empty_result():
    result = fit([])
    assert result.global_intercept == 0.0
    assert result.rater_intercepts == {}
    assert result.rater_factors == {}
    assert result.item_intercepts == {}
    assert result.item_factors == {}


def test_same_seed_same_result():
    ratings = two_camp_ratings()
    assert fit(ratings, seed=3, epochs=300) == fit(ratings, seed=3, epochs=300)


def test_duplicates_keep_the_last_rating():
    base = two_camp_ratings(per_camp=3, partisan_items=2)
    with_duplicate = [Rating("a0", "a-item0", NOT_HELPFUL), *base]
    assert fit(with_duplicate, epochs=200) == fit(base, epochs=200)


def test_single_rating_participant_is_fine():
    ratings = [*two_camp_ratings(per_camp=3, partisan_items=2), Rating("lone", "a-item0", SOMEWHAT)]
    result = fit(ratings, epochs=200)
    assert "lone" in result.rater_factors
    assert "lone" in result.rater_intercepts


def test_opposite_camps_get_opposite_factor_signs():
    result = fit(two_camp_ratings())
    a = [result.rater_factors[f"a{k}"] for k in range(10)]
    b = [result.rater_factors[f"b{k}"] for k in range(10)]
    assert all(x * a[0] > 0 for x in a)
    assert all(x * a[0] < 0 for x in b)


def test_invalid_value_raises():
    with pytest.raises(ValueError):
        Rating("r", "i", 0.7)
