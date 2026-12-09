"""Item statuses computed from the fitted model."""

from collections import Counter
from collections.abc import Iterable

from bridging.model import _dedupe_last, fit
from bridging.types import ItemScore, Rating, Status


def score(
    ratings: Iterable[Rating],
    *,
    seed: int = 0,
    min_ratings: int = 5,
    intercept_threshold: float = 0.40,
    max_abs_factor: float = 0.50,
) -> dict[str, ItemScore]:
    """Fit the model once and classify every rated item.

    Ratings are deduplicated like in `fit` (the last rating of a rater on an
    item is the one that counts, including toward `n_ratings`). The intercept
    compared to `intercept_threshold` is the item intercept of the fit, as in
    Community Notes: the global intercept mu is a separate term and is not
    added back.

    An item with fewer than `min_ratings` ratings is `insufficient_data`;
    otherwise it is `bridging` when its intercept is at least
    `intercept_threshold` and its factor is below `max_abs_factor` in absolute
    value, else `not_bridging`.
    """
    unique = _dedupe_last(ratings)
    if not unique:
        return {}

    result = fit(unique, seed=seed)
    counts = Counter(r.item_id for r in unique)
    scores: dict[str, ItemScore] = {}
    for item_id, n_ratings in counts.items():
        intercept = result.item_intercepts[item_id]
        factor = result.item_factors[item_id]
        status: Status
        if n_ratings < min_ratings:
            status = "insufficient_data"
        elif intercept >= intercept_threshold and abs(factor) < max_abs_factor:
            status = "bridging"
        else:
            status = "not_bridging"
        scores[item_id] = ItemScore(item_id, intercept, factor, n_ratings, status)
    return scores
