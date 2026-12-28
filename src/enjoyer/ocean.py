"""The Pacific sea floor on a regular grid.

The area is 5 S to 62 N and 120 E to 300 E (60 W). Longitudes are always degrees
east, never negative. Row 0 is the southernmost. z is the height of the sea floor
in metres, negative below sea level.

Contents:
    SeaFloor        a grid with its heights
    load            the stored 0.125 degree grid
    coarsen         means of k x k cells
    cell_at         row and column of a place
    depth_along     depths at arbitrary places, bilinear
    POINTS          buoys and forecast points
"""

from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
from numpy.typing import ArrayLike, NDArray

Array = NDArray[np.floating]

G = 9.81  # m/s^2
R = 6.371e6  # m, radius of the Earth
MIN_DEPTH = 20.0  # m, shallower sea is treated as this deep
SOUTH, WEST = -5.0, 120.0  # the lower left corner of the area
DATA = Path(__file__).resolve().parents[2] / "data"

# latitude, longitude
POINTS = {
    "21418": (38.718, 148.698),
    "21401": (42.617, 152.583),
    "21413": (30.528, 152.123),
    "hawaii": (19.620, 203.489),
    "hilo": (20.100, 205.200),
    "crescent": (42.000, 235.200),
    "46404": (45.858, 231.203),
    "46411": (39.328, 232.987),
}
STATIONS = tuple(POINTS)[:3]  # the buoys the source is fitted to
TARGETS = tuple(POINTS)[3:6]  # the places the forecast is for


@dataclass(frozen=True, eq=False)
class SeaFloor:
    """Heights z (lat, lon) in cell centres, spacing in degrees."""

    lon: Array
    lat: Array
    z: Array
    spacing: float

    @property
    def sea(self) -> NDArray[np.bool_]:
        return self.z < 0

    @property
    def depth(self) -> Array:
        """Metres of water: 0 on land, at least MIN_DEPTH at sea."""
        return np.where(self.sea, np.maximum(-self.z, MIN_DEPTH), 0.0)


@cache
def load() -> SeaFloor:
    """The stored sea floor, 536 x 1440 cells of 0.125 degrees."""
    with np.load(DATA / "seafloor.npz") as file:
        z = file["z"].astype(np.float64)
    spacing = 0.125
    lat = SOUTH + (np.arange(z.shape[0]) + 0.5) * spacing
    lon = WEST + (np.arange(z.shape[1]) + 0.5) * spacing
    for array in (z, lat, lon):
        array.flags.writeable = False  # the result is cached and shared
    return SeaFloor(lon=lon, lat=lat, z=z, spacing=spacing)


def coarsen(floor: SeaFloor, k: int) -> SeaFloor:
    """Means of k x k cells.

    Rows left over in the north and columns left over in the east are dropped.
    Raises ValueError if k is not between 1 and the number of rows.
    """
    ny, nx = floor.z.shape
    if not 1 <= k <= min(ny, nx):
        raise ValueError(f"k must be between 1 and {min(ny, nx)}, not {k}")
    my, mx = ny // k, nx // k
    z = floor.z[: my * k, : mx * k].reshape(my, k, mx, k).mean(axis=(1, 3))
    lat = floor.lat[: my * k].reshape(my, k).mean(axis=1)
    lon = floor.lon[: mx * k].reshape(mx, k).mean(axis=1)
    return SeaFloor(lon=lon, lat=lat, z=z, spacing=floor.spacing * k)


def cell_at(floor: SeaFloor, lat: float, lon: float) -> tuple[int, int]:
    """Row and column of the cell that contains a place.

    Raises ValueError for a place outside the grid.
    """
    j = int(np.floor((lat - floor.lat[0]) / floor.spacing + 0.5))
    i = int(np.floor((lon - floor.lon[0]) / floor.spacing + 0.5))
    if not (0 <= j < len(floor.lat) and 0 <= i < len(floor.lon)):
        raise ValueError(f"({lat}, {lon}) is outside the map")
    return j, i


def depth_along(floor: SeaFloor, lat: ArrayLike, lon: ArrayLike) -> Array:
    """Depths in metres at the given places, bilinear between cell centres."""
    y = np.clip((np.asarray(lat) - floor.lat[0]) / floor.spacing, 0, len(floor.lat) - 1)
    x = np.clip((np.asarray(lon) - floor.lon[0]) / floor.spacing, 0, len(floor.lon) - 1)
    j = np.minimum(y.astype(int), len(floor.lat) - 2)
    i = np.minimum(x.astype(int), len(floor.lon) - 2)
    s, t = y - j, x - i
    d = floor.depth
    south = (1 - t) * d[j, i] + t * d[j, i + 1]
    north = (1 - t) * d[j + 1, i] + t * d[j + 1, i + 1]
    return (1 - s) * south + s * north
