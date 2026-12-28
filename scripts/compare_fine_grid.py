"""How much would cells of half the size change the waves at Hawaii?

    uv run python scripts/compare_fine_grid.py

Computes the story and three of the random quakes on 0.0625 degrees and writes
data/fine_grid.json. Needs the downloads of fetch_data.py in data/raw/ and
takes about a quarter of an hour.
"""

import json
from concurrent.futures import ProcessPoolExecutor

import fetch_data
import numpy as np

from enjoyer import library, ocean, source, waves

PATH = ocean.DATA / "fine_grid.json"
SPACING = 0.0625
QUAKES = (16, 23, 26)  # of the random quakes
HAWAII = list(ocean.POINTS).index("hawaii")


def _means(raw: np.ndarray) -> np.ndarray:
    """Means over 3.75 raw cells along the first axis: 15 quarters each."""
    quarters = np.repeat(raw, 4, axis=0)
    return np.add.reduceat(quarters, np.arange(0, len(quarters), 15), axis=0) / 15


def fine_floor() -> ocean.SeaFloor:
    """The sea floor in cells of half the stored size, in whole metres."""
    first, last = fetch_data.ROWS
    parts = []
    for j in range(first, last, fetch_data.BAND):
        band = [
            fetch_data._block((j, j + fetch_data.BAND), columns)
            for columns in fetch_data.COLUMNS
        ]
        parts.append(np.concatenate(band, axis=1))
    raw = np.concatenate(parts).astype(np.float64)
    z = np.rint(_means(_means(raw).T).T)
    lat = ocean.SOUTH + (np.arange(z.shape[0]) + 0.5) * SPACING
    lon = ocean.WEST + (np.arange(z.shape[1]) + 0.5) * SPACING
    return ocean.SeaFloor(lon=lon, lat=lat, z=z, spacing=SPACING)


def record(quake: source.Quake) -> np.ndarray:
    """The heights at Hawaii on the fine grid, one value per minute."""
    floor = fine_floor()
    run = waves.simulate(
        floor,
        source.uplift(floor, quake),
        library.MINUTES / 60,
        points=[ocean.POINTS["hawaii"]],
    )
    return waves.per_minute(run, library.MINUTES)[0]


def summary(stored: np.ndarray, fine: np.ndarray) -> dict:
    """Highest waves and arrivals of the same quakes on both grids."""
    return {
        "spacing": SPACING,
        "key": library.current_key(),
        "quakes": ["story", *QUAKES],
        "height": [round(float(r.max()), 4) for r in stored],
        "height_fine": [round(float(r.max()), 4) for r in fine],
        "arrival": [waves.first_arrival(r) for r in stored],
        "arrival_fine": [waves.first_arrival(r) for r in fine],
    }


def main() -> None:
    runs = library.load()
    quakes = [source.STORY]
    quakes += [source.Quake(*runs.parameters[k]) for k in QUAKES]
    with ProcessPoolExecutor(4) as pool:
        fine = np.array(list(pool.map(record, quakes)))
    stored = np.array([runs.story[HAWAII], *(runs.quakes[k, HAWAII] for k in QUAKES)])
    PATH.write_text(json.dumps(summary(stored, fine), indent=1) + "\n")
    print(PATH.read_text())


if __name__ == "__main__":
    main()
