"""The stored fine runs: what every patch and every quake does at every point.

scripts/make_library.py computes them once on the 0.125 degree grid. The file
carries a key made from the code and the sea floor it was computed with, so an
old file is never used by accident.
"""

import hashlib
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np

from enjoyer.ocean import DATA, Array

PATH = DATA / "library.npz"
MINUTES = 660  # 11 hours
QUAKES = 180  # to test how often a 90 % range is right
CHOICES = 30  # the first ones, from which section 7 takes its earthquakes
SEED = 1


class StaleLibrary(RuntimeError):
    """The stored runs do not belong to the current code and sea floor."""


@dataclass(frozen=True, eq=False)
class Library:
    """Heights in metres, last axes (point, minute), points as in ocean.POINTS."""

    patches: Array  # (14, 8, 660), per metre of uplift
    story: Array  # (8, 660)
    quakes: Array  # (180, 8, 660)
    parameters: Array  # (180, 5), the fields of source.Quake


def current_key() -> str:
    """SHA-256 of the code and data the runs depend on."""
    here = Path(__file__).parent
    digest = hashlib.sha256()
    for path in (
        here / "ocean.py",
        here / "waves.py",
        here / "source.py",
        DATA / "seafloor.npz",
    ):
        digest.update(path.read_bytes())
    return digest.hexdigest()


@cache
def load(path: Path = PATH) -> Library:
    """The stored runs. Raises StaleLibrary if they are missing or out of date."""
    if not path.exists():
        raise StaleLibrary("run: uv run python scripts/make_library.py")
    with np.load(path) as file:
        if str(file["key"]) != current_key():
            raise StaleLibrary("run: uv run python scripts/make_library.py")
        names = ("patches", "story", "quakes", "parameters")
        arrays = {name: file[name].astype(np.float64) for name in names}
    for array in arrays.values():
        array.flags.writeable = False  # the result is cached and shared
    return Library(**arrays)
