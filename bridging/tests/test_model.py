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


def realistic_two_camps(seed: int, per_camp: int = 100, ratings_each: int = 10):
    """Two camps rate 8 partisan items oppositely and 4 consensus items helpfully."""
    import numpy as np

    rng = np.random.default_rng(seed)
    partisan = [f"p{j}" for j in range(8)]
    consensus = [f"c{j}" for j in range(4)]
    items = partisan + consensus
    ratings = []
    for camp, sign in (("a", 1), ("b", -1)):
        for k in range(per_camp):
            rater = f"{camp}{k}"
            for item in rng.choice(items, size=ratings_each, replace=False):
                if item.startswith("c"):
                    value = HELPFUL
                else:
                    likes = (int(item[1:]) % 2 == 0) == (sign == 1)
                    value = HELPFUL if likes else NOT_HELPFUL
                ratings.append(Rating(rater, str(item), value))
    return ratings


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_factors_separate_camps_at_realistic_size(seed):
    import numpy as np

    result = fit(realistic_two_camps(seed), seed=seed)
    factors = result.rater_factors
    sign_a = np.sign(np.median([factors[f"a{k}"] for k in range(100)]))
    assert sign_a != 0
    matching = sum(
        np.sign(factors[f"{c}{k}"]) == (sign_a if c == "a" else -sign_a)
        for c in "ab"
        for k in range(100)
    )
    assert matching >= 190
    assert np.median(np.abs(list(factors.values()))) > 0.1


def test_single_rating_participant_does_not_weigh_more():
    import numpy as np

    base = realistic_two_camps(0)
    without = fit(base)
    result = fit([*base, Rating("lone", "p0", HELPFUL)])
    others = [k for k in result.rater_factors if k != "lone"]
    for table in (result.rater_factors, result.rater_intercepts):
        assert np.isfinite(table["lone"])
        # Its few ratings may be fitted a little more freely, but never much more.
        assert abs(table["lone"]) <= 1.5 * np.median([abs(table[k]) for k in others])
    # Its influence on the items is negligible (factor sign is arbitrary: compare magnitudes).
    for item, factor in without.item_factors.items():
        assert abs(abs(result.item_factors[item]) - abs(factor)) < 0.01


@pytest.mark.parametrize("bad", [True, False, "1.0", None])
def test_rating_rejects_bools_and_non_numbers(bad):
    with pytest.raises(ValueError):
        Rating("r", "i", bad)
