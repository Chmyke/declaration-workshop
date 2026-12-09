"""One-dimensional matrix factorization of ratings.

prediction(u, n) = mu + i_u + i_n + f_u * f_n

The loss follows the published Community Notes formulation, each parameter
being penalized once per rating it appears in:

    L = (1/N) * sum over ratings of
        [(r - pred)^2 + reg_intercept * (mu^2 + i_u^2 + i_n^2)
                      + reg_factor * (f_u^2 + f_n^2)]

so the penalty gradient of a parameter is 2 * reg * param * count / N. This is
scale-free in N: a plain sum of penalties against a mean squared error made the
regularization dominate on large datasets and collapsed every factor to ~0.
Minimized by full-batch gradient descent, with each parameter's step divided
by its share of the ratings so that convergence speed does not depend on N.
"""

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

from bridging.types import Rating


@dataclass(frozen=True)
class FitResult:
    global_intercept: float
    rater_intercepts: dict[str, float]
    rater_factors: dict[str, float]
    item_intercepts: dict[str, float]
    item_factors: dict[str, float]


def _dedupe_last(ratings: Iterable[Rating]) -> list[Rating]:
    """Keep the last rating per (rater_id, item_id), in input order."""
    latest: dict[tuple[str, str], Rating] = {}
    for rating in ratings:
        latest[(rating.rater_id, rating.item_id)] = rating
    return list(latest.values())


def fit(
    ratings: Iterable[Rating],
    *,
    seed: int = 0,
    epochs: int = 2000,
    lr: float = 0.05,
    reg_intercept: float = 0.15,
    reg_factor: float = 0.03,
) -> FitResult:
    unique = _dedupe_last(ratings)
    if not unique:
        return FitResult(0.0, {}, {}, {}, {})

    # Sorted ids make the index mapping, hence the result, independent of input order.
    rater_ids = sorted({r.rater_id for r in unique})
    item_ids = sorted({r.item_id for r in unique})
    rater_index = {rid: k for k, rid in enumerate(rater_ids)}
    item_index = {iid: k for k, iid in enumerate(item_ids)}
    u = np.array([rater_index[r.rater_id] for r in unique])
    n = np.array([item_index[r.item_id] for r in unique])
    y = np.array([r.value for r in unique], dtype=float)
    count = len(y)
    n_raters, n_items = len(rater_ids), len(item_ids)

    rng = np.random.default_rng(seed)
    f_u = rng.normal(0.0, 0.1, n_raters)
    f_n = rng.normal(0.0, 0.1, n_items)
    i_u = np.zeros(n_raters)
    i_n = np.zeros(n_items)
    mu = float(y.mean())
    rater_count = np.bincount(u, minlength=n_raters) / count
    item_count = np.bincount(n, minlength=n_items) / count

    for _ in range(epochs):
        error = mu + i_u[u] + i_n[n] + f_u[u] * f_n[n] - y
        scaled = 2.0 * error / count
        grad_mu = scaled.sum() + 2 * reg_intercept * mu
        grad_i_u = (
            np.bincount(u, weights=scaled, minlength=n_raters)
            + 2 * reg_intercept * i_u * rater_count
        )
        grad_i_n = (
            np.bincount(n, weights=scaled, minlength=n_items) + 2 * reg_intercept * i_n * item_count
        )
        grad_f_u = (
            np.bincount(u, weights=scaled * f_n[n], minlength=n_raters)
            + 2 * reg_factor * f_u * rater_count
        )
        grad_f_n = (
            np.bincount(n, weights=scaled * f_u[u], minlength=n_items)
            + 2 * reg_factor * f_n * item_count
        )
        # Each step is divided by the parameter's share of the ratings
        # (diagonal preconditioning): the minimum is unchanged, but the step
        # size no longer shrinks as the dataset grows.
        mu -= lr * grad_mu
        i_u -= lr * grad_i_u / rater_count
        i_n -= lr * grad_i_n / item_count
        f_u -= lr * grad_f_u / rater_count
        f_n -= lr * grad_f_n / item_count

    return FitResult(
        global_intercept=mu,
        rater_intercepts=dict(zip(rater_ids, map(float, i_u), strict=True)),
        rater_factors=dict(zip(rater_ids, map(float, f_u), strict=True)),
        item_intercepts=dict(zip(item_ids, map(float, i_n), strict=True)),
        item_factors=dict(zip(item_ids, map(float, f_n), strict=True)),
    )
