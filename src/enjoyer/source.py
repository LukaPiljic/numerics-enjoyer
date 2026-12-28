"""Earthquakes under the sea: how the sea floor moves.

The water is raised together with the sea floor, so the uplift is also the first
wave. Every earthquake here is invented.

Contents:
    Quake, STORY    an earthquake, and the one of the story
    PATCHES, patch  14 round hills that together can imitate any quake here
    uplift          the uplift of a quake
    random_quake    a quake drawn at random

Conventions: degrees for places and sizes, metres for heights. Uplifts are 0 on
land.
"""

import math
from dataclasses import dataclass

import numpy as np

from enjoyer.ocean import Array, SeaFloor

PATCH_SIZE = 0.6  # degrees
SINKING = 0.25  # the land side sinks by this share of the height ...
SINKING_WEST = 1.3  # ... this many degrees west of the rise


@dataclass(frozen=True)
class Quake:
    """A place, the height of the uplift in metres, and its size in degrees:
    length from north to south, width from east to west."""

    lat: float
    lon: float
    height: float
    length: float
    width: float


STORY = Quake(lat=37.2, lon=143.5, height=5.0, length=1.0, width=0.5)
# two rows along the trench, each from south to north
PATCHES = tuple((35.2 + k, lon) for lon in (142.4, 143.6) for k in range(7))


def bump(floor: SeaFloor, lat: float, lon: float, north: float, east: float) -> Array:
    """A smooth hill, 1 high, with the given sizes in degrees of arc."""
    y = (floor.lat[:, None] - lat) / north
    x = (floor.lon - lon) * math.cos(math.radians(lat)) / east
    return np.where(floor.sea, np.exp(-(x**2 + y**2)), 0.0)


def patch(floor: SeaFloor, k: int) -> Array:
    """Patch number k, 1 m high."""
    return bump(floor, *PATCHES[k], PATCH_SIZE, PATCH_SIZE)


def uplift(floor: SeaFloor, quake: Quake) -> Array:
    """The sea floor rises at the trench and sinks on the land side."""
    q = quake
    rise = bump(floor, q.lat, q.lon, q.length, q.width)
    fall = bump(floor, q.lat, q.lon - SINKING_WEST, q.length, q.width)
    return q.height * (rise - SINKING * fall)


def random_quake(rng: np.random.Generator) -> Quake:
    """An earthquake somewhere along the trench, weak to strong."""
    return Quake(
        lat=rng.uniform(36, 40.5),
        lon=rng.uniform(142.9, 143.8),
        height=rng.uniform(2, 8),
        length=rng.uniform(0.6, 1.6),
        width=rng.uniform(0.4, 0.65),
    )
