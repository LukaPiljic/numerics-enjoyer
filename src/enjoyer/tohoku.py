"""The method against the tsunami of 11 March 2011.

The first 90 minutes of three buoys give the source, and the source gives the
wave at three buoys on the other side of the ocean, where it was measured too.
The rule was fixed before the first fit.

Contents:
    records     the measured heights, one per minute
    check       measured and predicted curves with their errors
"""

from dataclasses import dataclass
from functools import cache

import numpy as np

from enjoyer import forecast, library
from enjoyer.ocean import DATA, POINTS, STATIONS, Array
from enjoyer.waves import first_arrival

PATH = DATA / "dart_2011.csv"
FIRST = -60  # the minute the records start at
# station to its name in ocean.POINTS: near Hawaii, off Oregon, off California
COMPARED = {"51407": "hawaii", "46404": "46404", "46411": "46411"}
FIT = {"minutes": 90, "start": 15, "prior_sd": 4.0}
WINDOW = (-60, 120)  # minutes around the predicted first arrival
SHIFTS = np.arange(-60, 61)  # minutes


@dataclass(frozen=True, eq=False)
class StationResult:
    """Heights in metres, one per minute after the earthquake."""

    station: str
    measured: Array
    predicted: Array
    low: Array  # 5 % and 95 % of the sampled waves
    high: Array
    window: tuple[int, int]
    arrival_error: int  # minutes, positive if the real wave came later
    crest_error: float  # share of the measured crest, positive if too high
    inside: float  # share of the minutes after the arrival within low and high


@cache
def records() -> dict[str, Array]:
    """Station to heights in metres, the first one at minute FIRST."""
    table = np.genfromtxt(PATH, delimiter=",", skip_header=1)
    return {f"{k:.0f}": table[table[:, 0] == k, 2] for k in np.unique(table[:, 0])}


def best_shift(measured: Array, predicted: Array, window: tuple[int, int]) -> int:
    """How many minutes later than predicted the measured wave came: the shift
    with the highest correlation inside the window. Both start at minute 0."""
    minutes = np.arange(*window)
    scores = []
    for shift in SHIFTS:
        inside = minutes + shift
        ok = (inside >= 0) & (inside < len(measured))
        pair = predicted[minutes[ok]], measured[inside[ok]]
        scores.append(np.corrcoef(*pair)[0, 1])
    return int(SHIFTS[np.argmax(scores)])


@cache
def check() -> tuple[StationResult, ...]:
    """Fit the near buoys, predict the far ones, compare."""
    data = {name: heights[-FIRST:] for name, heights in records().items()}
    patches = library.load().patches
    near = np.array([data[name][: library.MINUTES] for name in STATIONS])
    fit = forecast.fit_source(patches[:, : len(STATIONS)], near, **FIT)
    samples = forecast.source_samples(fit, np.random.default_rng(11), 500)
    results = []
    for station, point in COMPARED.items():
        waves = patches[:, list(POINTS).index(point)]
        predicted = fit.mean @ waves
        low, high = np.quantile(samples @ waves, [0.05, 0.95], axis=0)
        arrival = first_arrival(predicted)
        window = max(0, arrival + WINDOW[0]), min(library.MINUTES, arrival + WINDOW[1])
        inside = slice(*window)
        crest = data[station][inside].max()
        after = slice(arrival, window[1])
        real = data[station][after]
        results.append(
            StationResult(
                station=station,
                measured=data[station],
                predicted=predicted,
                low=low,
                high=high,
                window=window,
                arrival_error=best_shift(data[station], predicted, window),
                crest_error=float(predicted[inside].max() / crest - 1),
                inside=float(np.mean((low[after] <= real) & (real <= high[after]))),
            )
        )
    return tuple(results)
