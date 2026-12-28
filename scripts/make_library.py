"""Compute the 195 fine runs of data/library.npz (enjoyer.library).

    uv run python scripts/make_library.py

14 patches, the story and 180 random quakes, 11 hours each on 0.125 degrees.
Takes about an hour.
"""

import dataclasses
import os
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from enjoyer import library, ocean, source, waves


def record(job: tuple[str, int | source.Quake]) -> np.ndarray:
    """The heights at all points, one value per minute."""
    name, what = job
    start = time.perf_counter()
    floor = ocean.load()
    if isinstance(what, source.Quake):
        eta0 = source.uplift(floor, what)
    else:
        eta0 = source.patch(floor, what)
    hours = library.MINUTES / 60
    run = waves.simulate(floor, eta0, hours, points=list(ocean.POINTS.values()))
    if run.exploded_at is not None:
        raise RuntimeError(f"{name} exploded")
    print(f"{name}: {time.perf_counter() - start:.0f} s", flush=True)
    return waves.per_minute(run, library.MINUTES)


def main() -> None:
    rng = np.random.default_rng(library.SEED)
    quakes = [source.random_quake(rng) for _ in range(library.QUAKES)]
    jobs = [(f"patch {k}", k) for k in range(len(source.PATCHES))]
    jobs += [("story", source.STORY)]
    jobs += [(f"quake {k}", quake) for k, quake in enumerate(quakes)]
    # memory bandwidth is the limit: more than four at once are not faster
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        records = np.array(list(pool.map(record, jobs)))
    n = len(source.PATCHES)
    np.savez_compressed(
        library.PATH,
        patches=records[:n].astype(np.float16),
        story=records[n].astype(np.float16),
        quakes=records[n + 1 :].astype(np.float16),
        parameters=np.array([dataclasses.astuple(q) for q in quakes]),
        key=np.array(library.current_key()),
    )
    size = library.PATH.stat().st_size / 1e6
    print(f"{library.PATH.name}: {len(jobs)} runs, {size:.2f} MB")


if __name__ == "__main__":
    main()
