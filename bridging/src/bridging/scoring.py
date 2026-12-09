"""Item statuses computed from the fitted model."""

from collections import Counter
from collections.abc import Iterable

from bridging.model import dedupe_last, fit
from bridging.types import HELPFUL, ItemScore, Rating, Status


def score(
    ratings: Iterable[Rating],
    *,
    seed: int = 0,
    min_ratings: int = 5,
    intercept_threshold: float = 0.30,
    max_abs_factor: float = 0.50,
    min_helpful_per_side: int = 2,
    min_side_share: float = 0.2,
    side_factor_cutoff: float = 0.1,
) -> dict[str, ItemScore]:
    """Fit the model once and classify every rated item.

    Ratings are deduplicated like in `fit` (the last rating of a rater on an
    item is the one that counts, including toward `n_ratings`). The intercept
    compared to `intercept_threshold` is the item intercept of the fit, as in
    Community Notes: the global intercept mu is a separate term and is not
    added back.

    An item with fewer than `min_ratings` ratings is `insufficient_data`;
    otherwise it is `bridging` when all of these hold, else `not_bridging`:
    its intercept is at least `intercept_threshold`, its factor is below
    `max_abs_factor` in absolute value, and the rater-diversity guard holds.

    The guard looks at the item's helpful raters: those with a rater factor of
    at least `side_factor_cutoff` form the positive side, those at or below
    minus the cutoff the negative side. It holds when each side has at least
    `min_helpful_per_side` raters and the smaller side is at least
    `min_side_share` of the two sides combined. Raters near zero belong to
    neither side. The design intent is that a brigade can only slow an idea
    down, not promote one, since support from a single side is not enough.
    This is verified on the simulated scenarios, not guaranteed: adaptive or
    mixed-factor brigades are not excluded.
    """
    unique = dedupe_last(ratings)
    if not unique:
        return {}

    result = fit(unique, seed=seed)
    counts = Counter(r.item_id for r in unique)
    helpful_by_item: dict[str, list[str]] = {}
    for r in unique:
        if r.value == HELPFUL:
            helpful_by_item.setdefault(r.item_id, []).append(r.rater_id)
    scores: dict[str, ItemScore] = {}
    for item_id, n_ratings in counts.items():
        intercept = result.item_intercepts[item_id]
        factor = result.item_factors[item_id]
        factors = [result.rater_factors[rid] for rid in helpful_by_item.get(item_id, [])]
        negative = sum(f <= -side_factor_cutoff for f in factors)
        positive = sum(f >= side_factor_cutoff for f in factors)
        smaller = min(negative, positive)
        diverse = smaller >= min_helpful_per_side and smaller >= min_side_share * (
            negative + positive
        )
        status: Status
        if n_ratings < min_ratings:
            status = "insufficient_data"
        elif intercept >= intercept_threshold and abs(factor) < max_abs_factor and diverse:
            status = "bridging"
        else:
            status = "not_bridging"
        scores[item_id] = ItemScore(
            item_id, intercept, factor, n_ratings, status, (negative, positive)
        )
    return scores
