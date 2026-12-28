"""Everything the page needs, computed here and written as small files.

    write(folder)       seafloor.bin, records.bin, story.bin, quakes.bin,
                        tohoku.json, facts.json
    write_reference()   tests/js/reference.json: what JavaScript must reproduce

A fact is a number that appears in the text of the page, with its value and the
way it is written. No number is typed into the page by hand.
"""

import base64
import dataclasses
import json
import math
from functools import cache
from pathlib import Path

import numpy as np

from enjoyer import forecast, library, ocean, source, tohoku, waves
from enjoyer.ocean import Array

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "tests" / "js" / "reference.json"
FINE_GRID = ocean.DATA / "fine_grid.json"  # by scripts/compare_fine_grid.py
UNIT = 1e-4  # metres: records are stored in tenths of a millimetre
PAGE_POINTS = 6  # the page uses the first six of ocean.POINTS
PIECES = [2**k for k in range(9)]
THRESHOLD = 0.2  # metres in the open sea: above it, leave the beach
HAWAII = list(ocean.POINTS).index("hawaii")
COST_OF_ALARM, COST_OF_MISS = 1, 10
CHOICE_MINUTES = 90  # of buoy data for each earthquake of section 7
OPEN_CHANCES = (0.12, 0.9)  # after an hour: neither side is sure
PLACES = {"51407": "near Hawaii", "46404": "off Oregon", "46411": "off California"}


def _int16(values: Array, unit: float = 1.0) -> np.ndarray:
    scaled = np.rint(np.asarray(values) / unit)
    if np.abs(scaled).max() > 32767:
        raise ValueError("a value does not fit into 16 bits")
    return scaled.astype("<i2")


@cache
def page_floor() -> ocean.SeaFloor:
    """The 0.25 degree sea floor in whole metres, exactly as the page gets it."""
    floor = ocean.coarsen(ocean.load(), 2)
    return dataclasses.replace(floor, z=_int16(floor.z).astype(np.float64))


def patch_records() -> np.ndarray:
    """What each patch does at the page's points, (14, 6, 660)."""
    return _int16(library.load().patches[:, :PAGE_POINTS], UNIT)


def story_records() -> np.ndarray:
    """The story at the page's points, (6, 660), the buoys with their noise."""
    story = library.load().story[:PAGE_POINTS].copy()
    story[:3] += np.random.default_rng(7).normal(0, 0.03, story[:3].shape)
    return _int16(story, UNIT)


@cache
def choice_quakes() -> np.ndarray:
    """The earthquakes of section 7, (n, 1 + 3 * 90): first the highest wave at
    Hawaii, then the noisy records of the three buoys.

    Of the first 30 random earthquakes only those stay whose chance of a high
    wave is open after one hour. The true height plays no part in the selection.
    """
    stored = library.load()
    noise, rng = np.random.default_rng(8), np.random.default_rng(9)
    rows = []
    for quake in stored.quakes[: library.CHOICES]:
        buoys = quake[:3] + noise.normal(0, 0.03, quake[:3].shape)
        fit = forecast.fit_source(stored.patches[:, :3], buoys, 60)
        crests = forecast.crest_samples(stored.patches[:, HAWAII], fit, rng, 4000)
        low, high = OPEN_CHANCES
        if low <= forecast.chance_above(crests, THRESHOLD) <= high:
            crest = quake[HAWAII].max()
            rows.append(np.concatenate([[crest], buoys[:, :CHOICE_MINUTES].ravel()]))
    return _int16(np.array(rows), UNIT)


# --- the 2011 check ---------------------------------------------------------


def tohoku_curves() -> list[dict]:
    """Measured and computed heights around the arrival, for the charts."""
    curves = []
    for result in tohoku.check():
        inside = slice(*result.window)
        heights = {
            name: np.round(getattr(result, name)[inside], 3).tolist()
            for name in ("measured", "predicted", "low", "high")
        }
        curves.append({"station": result.station, "from": result.window[0], **heights})
    return curves


def _span(values: list[int], unit: str) -> str:
    low, high = min(values), max(values)
    return f"{low} {unit}" if low == high else f"{low} to {high} {unit}"


def arrival_sentence(errors: list[int]) -> str:
    """errors in minutes, positive if the real wave came later."""
    size = _span([abs(e) for e in errors], "minutes")
    if min(errors) > 0:
        return f"The real waves came {size} later than computed"
    if max(errors) < 0:
        return f"The real waves came {size} earlier than computed"
    return f"The computed arrivals were off by {size}"


def crest_sentence(errors: dict[str, float]) -> str:
    """errors as shares of the measured crest, positive if computed too high."""
    parts = [
        f"{abs(100 * e):.0f} % too {'high' if e > 0 else 'low'} {PLACES[station]}"
        for station, e in errors.items()
    ]
    return f"The highest wave was computed {', '.join(parts[:-1])} and {parts[-1]}"


# --- facts ----------------------------------------------------------------


def fine_grid(path: Path = FINE_GRID) -> dict:
    """The waves at Hawaii in four quakes on 0.125 and on 0.0625 degrees.

    Raises StaleLibrary if the file does not belong to the current solver.
    """
    found = json.loads(path.read_text(encoding="utf-8"))
    if found["key"] != library.current_key():
        raise library.StaleLibrary("run: uv run python scripts/compare_fine_grid.py")
    return found


def _grid_heights() -> list[tuple[float, float]]:
    """The highest wave near Hawaii in the story, by grid spacing in degrees.
    All from records with one value per minute, like the stored runs."""
    fine = fine_grid()
    rows = [
        (fine["spacing"], fine["height_fine"][0]),
        (0.125, float(library.load().story[HAWAII].max())),
    ]
    for k in (2, 4, 8, 16):
        floor = ocean.coarsen(ocean.load(), k)
        run = waves.simulate(
            floor,
            source.uplift(floor, source.STORY),
            library.MINUTES / 60,
            points=[ocean.POINTS["hawaii"]],
        )
        rows.append(
            (floor.spacing, float(waves.per_minute(run, library.MINUTES).max()))
        )
    return rows


def one_part_in(share: float) -> str:
    """A round number that is certainly larger than the share."""
    return f"one part in {10 ** math.floor(-math.log10(share)):,}"


def _single_precision_error() -> float:
    """Largest difference between 32 and 64 bit numbers during the eleven hours,
    as a share of the largest wave at that time.

    Looked at four times: the difference jumps up and down, so its last value
    alone could be a lucky one.
    """
    floor = page_floor()
    eta0 = source.uplift(floor, source.STORY)
    shares = []
    for hours in (4, 8, 10, library.MINUTES / 60):
        single, double = (
            waves.simulate(floor, eta0, hours, dtype=t).eta
            for t in (np.float32, np.float64)
        )
        shares.append(np.abs(single - double).max() / np.abs(double).max())
    return float(max(shares))


@cache
def facts() -> dict[str, dict]:
    """Name to {"value": number or list, "text": how the page writes it}."""
    floor = page_floor()
    start = (source.STORY.lat, source.STORY.lon)
    hawaii = ocean.POINTS["hawaii"]
    story = library.load().story
    depth = ocean.load().depth[ocean.cell_at(ocean.load(), *hawaii)]
    dt = 0.7 * waves.step_limit(floor)
    grids = _grid_heights()

    found: dict[str, tuple] = {}
    speed = math.sqrt(ocean.G * 4000) * 3.6
    found["speed_4000_kmh"] = speed, f"{speed:.0f}"
    arrival = waves.first_arrival(story[HAWAII])
    found["hawaii_arrival_minutes"] = arrival, f"{arrival}"
    found["hawaii_arrival_hours"] = arrival / 60, f"{arrival / 60:.1f}"
    km = waves.distance(start, hawaii) / 1000
    found["hawaii_distance_km"] = km, f"{round(km, -1):,.0f}"
    found["hawaii_height"] = grids[1][1], f"{grids[1][1]:.2f}"
    found["hawaii_height_coarse"] = grids[-1][1], f"{grids[-1][1]:.2f}"
    found["grid_table"] = (
        [list(row) for row in grids],
        "".join(
            f'<tr data-spacing="{spacing:g}"><td>{spacing:g}°</td>'
            f"<td>{height:.2f} m</td></tr>"
            for spacing, height in grids
        ),
    )
    fine = fine_grid()
    pairs = zip(fine["height"], fine["height_fine"], strict=True)
    changes = [abs(after / before - 1) for before, after in pairs]
    low, high = min(changes), max(changes)
    found["fine_height_change"] = [low, high], f"{100 * low:.0f} to {100 * high:.0f} %"
    pairs = zip(fine["arrival"], fine["arrival_fine"], strict=True)
    shift = max(abs(after - before) for before, after in pairs)
    found["fine_arrival_change"] = shift, f"{shift} minute{'' if shift == 1 else 's'}"
    for pieces in PIECES:
        minutes = waves.travel_time(floor, start, hawaii, pieces)
        found[f"travel_time_{pieces}"] = minutes, f"{minutes:.0f}"
    steps = math.ceil(library.MINUTES * 60 / dt)
    found["steps_11h"] = steps, f"{steps:,}"
    found["dt_seconds"] = dt, f"{dt:.0f}"
    found["cells"] = floor.z.size, f"{floor.z.size:,}"
    error = _single_precision_error()
    found["single_precision_error"] = error, one_part_in(error)
    found["test_quakes"] = library.QUAKES, f"{library.QUAKES}"
    honest = forecast.coverage(60)
    found["coverage_honest_60"] = honest, f"{100 * honest:.0f} %"
    for place in ("hawaii", "crescent"):
        share = forecast.coverage_by_place(60)[place]
        found[f"coverage_{place}_60"] = share, f"{100 * share:.0f} %"
    blind = forecast.coverage(60, model_error=0, prior_sd=4)
    found["coverage_overconfident_60"] = blind, f"{100 * blind:.0f} %"
    coast = forecast.greens_law(THRESHOLD, depth)
    found["threshold"] = THRESHOLD, f"{THRESHOLD:g}"
    found["threshold_coast"] = coast, f"{coast:.1f}"
    share = COST_OF_ALARM / (COST_OF_ALARM + COST_OF_MISS)
    found["warn_from"] = share, f"{100 * share:.0f} %"
    arrivals = {r.station: r.arrival_error for r in tohoku.check()}
    found["tohoku_arrival_errors"] = arrivals, arrival_sentence([*arrivals.values()])
    crests = {r.station: r.crest_error for r in tohoku.check()}
    found["tohoku_crest_errors"] = crests, crest_sentence(crests)
    shares = [round(100 * r.inside) for r in tohoku.check()]
    found["tohoku_inside"] = shares, _span(shares, "%")
    return {name: {"value": v, "text": t} for name, (v, t) in found.items()}


# --- files ----------------------------------------------------------------


def write(folder: Path) -> None:
    """Write all data files of the page into a folder."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "seafloor.bin").write_bytes(_int16(page_floor().z).tobytes())
    (folder / "records.bin").write_bytes(patch_records().tobytes())
    (folder / "story.bin").write_bytes(story_records().tobytes())
    (folder / "quakes.bin").write_bytes(choice_quakes().tobytes())
    (folder / "tohoku.json").write_text(
        json.dumps(tohoku_curves(), separators=(",", ":")) + "\n", encoding="utf-8"
    )
    (folder / "facts.json").write_text(
        json.dumps(facts(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )


def _base64(array: np.ndarray) -> str:
    return base64.b64encode(array.tobytes()).decode("ascii")


def reference() -> dict:
    """Small results that the JavaScript tests compare with.

    Both sides start from the same rounded numbers, so any difference comes from
    the code. Arrays are base64 of little-endian int16 (i2) or float32 (f4).
    """
    coarse = ocean.coarsen(page_floor(), 2)
    floor = dataclasses.replace(coarse, z=_int16(coarse.z).astype(np.float64))
    dt = 0.7 * waves.step_limit(floor)
    names = ("21418", "21401")
    run = waves.simulate(
        floor,
        source.uplift(floor, source.STORY),
        (200 - 0.5) * dt / 3600,
        points=[ocean.POINTS[name] for name in names],
    )
    patches, story = patch_records() * UNIT, story_records() * UNIT
    fits = {}
    for label, options in {
        "honest": {"model_error": 0.2, "prior_sd": 2.0},
        "overconfident": {"model_error": 0.0, "prior_sd": 4.0},
    }.items():
        for minutes in (30, 60, 120):
            fit = forecast.fit_source(patches[:, :3], story[:3], minutes, **options)
            crests = forecast.crest_samples(
                patches[:, HAWAII], fit, np.random.default_rng(0), 40_000
            )
            fits[f"{label} {minutes}"] = {
                "mean": fit.mean.tolist(),
                "cov": fit.cov.ravel().tolist(),
                "quantiles": np.quantile(crests, [0.05, 0.5, 0.95]).tolist(),
            }
    return {
        "floor": {
            "nx": len(floor.lon),
            "ny": len(floor.lat),
            "west": ocean.WEST,
            "south": ocean.SOUTH,
            "spacing": floor.spacing,
            "z_i2": _base64(_int16(floor.z)),
        },
        "quake": dataclasses.asdict(source.STORY),
        "points": [ocean.POINTS[name] for name in names],
        "step_limit": waves.step_limit(floor),
        "steps": len(run.minutes) - 1,
        "eta_every_third_f4": _base64(run.eta[::3, ::3].astype("<f4")),
        "records_f4": _base64(run.records.T.astype("<f4")),
        "patch_records_i2": _base64(patch_records()[:, :4]),
        "story_records_i2": _base64(story_records()[:4]),
        "fits": fits,
    }


def write_reference(path: Path = REFERENCE) -> None:
    path.write_text(json.dumps(reference()) + "\n", encoding="utf-8")
