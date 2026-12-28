"""From three buoys to a forecast with an error bar.

The wave equation is linear: twice the uplift gives twice the wave, and two
uplifts together give the sum of their waves. So the unknown earthquake is
written as a sum of 14 patches whose waves are known (enjoyer.library), and
finding it means finding 14 numbers: linear least squares.

The Bayesian version starts from a prior (uplifts of a few metres, neighbours
alike) and returns a mean and a covariance instead of one answer. Two sources
of error enter: the noise of the buoys, and the error of the model itself, which
grows with the size of the wave.

Contents:
    fit_source      mean and covariance of the 14 uplifts
    source_samples  sources drawn from a fit
    crest_samples   the highest wave each of them causes at a place
    chance_above    share of samples above a threshold
    greens_law      a rough height at the coast from one in the open sea
    warn            the decision, given the costs of both mistakes
    crest_range     the 90 % range of a forecast
    coverage        how often such ranges hold the truth
"""

from dataclasses import dataclass
from functools import cache

import numpy as np
from numpy.typing import ArrayLike

from enjoyer import library
from enjoyer.ocean import POINTS, STATIONS, TARGETS, Array
from enjoyer.source import PATCHES

# neighbouring minutes and model errors are not independent: five minutes
# together count as one measurement
CORRELATED_MINUTES = 5
PRIOR_LENGTH = 1.5  # degrees of latitude over which uplifts are alike
COS_LAT = 0.79  # cosine of the latitude of the trench, for east-west distances


@dataclass(frozen=True, eq=False)
class Fit:
    """What the buoys say about the 14 uplifts, in metres."""

    mean: Array  # (14,)
    cov: Array  # (14, 14)


def prior_covariance(prior_sd: float) -> Array:
    """Before any data: standard deviation prior_sd, neighbours alike."""
    lat, lon = np.array(PATCHES).T
    y = (lat[:, None] - lat) / PRIOR_LENGTH
    x = COS_LAT * (lon[:, None] - lon)
    return prior_sd**2 * np.exp(-(y**2 + x**2) / 2)


def fit_source(
    patches: ArrayLike,
    data: ArrayLike,
    minutes: int,
    *,
    start: int = 0,
    noise: float = 0.03,
    model_error: float = 0.2,
    prior_sd: float = 2.0,
) -> Fit:
    """Fit the uplifts to the data of the minutes start to minutes - 1.

    patches has the shape (14, stations, minutes), data (stations, minutes),
    both in metres. noise is the standard deviation of a buoy in metres,
    model_error a share of the largest height a buoy has seen so far.
    Raises ValueError if the time span is empty or longer than the data.

    Cost: O(14^2 * stations * minutes) for the sums, O(14^3) for the solve.
    """
    A, y = np.asarray(patches, dtype=float), np.asarray(data, dtype=float)
    if not 0 <= start < minutes <= y.shape[1]:
        raise ValueError(
            f"the minutes {start} to {minutes} are not within 0 to {y.shape[1]}"
        )
    A, y = A[:, :, start:minutes], y[:, start:minutes]
    variance = noise**2 + (model_error * np.abs(y).max(axis=1)) ** 2
    weight = 1 / (CORRELATED_MINUTES * variance)
    weighted = A * weight[:, None]
    precision = np.linalg.inv(prior_covariance(prior_sd)) + np.einsum(
        "ast,bst->ab", weighted, A
    )
    cov = np.linalg.inv(precision)
    cov = (cov + cov.T) / 2
    return Fit(mean=cov @ np.einsum("ast,st->a", weighted, y), cov=cov)


def source_samples(fit: Fit, rng: np.random.Generator, n: int) -> Array:
    """n sources that all agree with the data, shape (n, 14)."""
    factor = np.linalg.cholesky(fit.cov)
    return fit.mean + rng.standard_normal((n, len(fit.mean))) @ factor.T


def crest_samples(
    patches_at_target: ArrayLike, fit: Fit, rng: np.random.Generator, n: int = 500
) -> Array:
    """The highest wave at a place for each of n sampled sources, in metres.

    patches_at_target has the shape (14, minutes).
    """
    waves = source_samples(fit, rng, n) @ np.asarray(patches_at_target, dtype=float)
    return waves.max(axis=1)


def chance_above(samples: ArrayLike, threshold: float) -> float:
    """The share of samples above the threshold."""
    return float(np.mean(np.asarray(samples) > threshold))


def greens_law(height: float, depth: float, shore_depth: float = 10.0) -> float:
    """The height of the same wave in shallow water: it slows down and piles up.

    A rough estimate. Bays, reefs and flooding are not in it.
    """
    return height * (depth / shore_depth) ** 0.25


def warn(chance: float, cost_of_alarm: float = 1.0, cost_of_miss: float = 10.0) -> bool:
    """Warn when a miss is expected to cost more than a false alarm."""
    return chance * cost_of_miss > cost_of_alarm * (1 - chance)


def crest_range(
    data: ArrayLike, target: int, minutes: int, rng: np.random.Generator, **options
) -> tuple[float, float]:
    """The 5 % and 95 % heights at a point (its number in ocean.POINTS), from
    the first minutes of buoy data. options go to fit_source."""
    patches = library.load().patches
    fit = fit_source(patches[:, : len(STATIONS)], data, minutes, **options)
    low, high = np.quantile(crest_samples(patches[:, target], fit, rng), [0.05, 0.95])
    return float(low), float(high)


def coverage(minutes: int, **options) -> float:
    """How often the 90 % range holds the true height, over all target points.

    An honest method reaches about 0.9. options go to fit_source.
    """
    return float(np.mean([*coverage_by_place(minutes, **options).values()]))


@cache
def coverage_by_place(minutes: int, **options) -> dict[str, float]:
    """The same for each target point: 180 random quakes, buoys with 3 cm of
    noise."""
    names = list(POINTS)
    noise, rng = np.random.default_rng(5), np.random.default_rng(6)
    hits: dict[str, list[bool]] = {name: [] for name in TARGETS}
    for quake in library.load().quakes:
        buoys = quake[: len(STATIONS)]
        data = buoys + noise.normal(0, 0.03, buoys.shape)
        for name in TARGETS:
            target = names.index(name)
            low, high = crest_range(data, target, minutes, rng, **options)
            hits[name].append(low <= quake[target].max() <= high)
    return {name: float(np.mean(found)) for name, found in hits.items()}
