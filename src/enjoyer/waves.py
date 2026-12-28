"""Long waves on the ocean: the linear shallow water equations on the sphere.

A tsunami is much longer than the ocean is deep, so the whole water column moves
together and two rules are enough: a slope of the surface pushes water downhill,
and where more water flows in than out the surface rises.

The heights eta sit in the cell centres, the flows u (east) and v (north) on the
edges between the cells. Flows and heights take turns, half a step apart, each
computed from the newest values of the other (leapfrog). This is stable only
while the wave crosses less than about one cell per step: step_limit.

Contents:
    step_limit      the largest stable time step
    simulate        run the wave, record it at points
    per_minute      records at whole minutes
    first_arrival   when a record starts to move
    travel_time     the time along a great circle, without a simulation

Conventions: places are (latitude, longitude) in degrees, times are minutes
after the earthquake, heights are metres above the calm sea.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from enjoyer.ocean import MIN_DEPTH, Array, G, R, SeaFloor, cell_at, depth_along

SPONGE_DEGREES = 3.0  # width of the absorbing border
SPONGE_STRENGTH = 0.12
EXPLODED = 1000.0  # metres; no wave is this high
CHECK_EVERY = 10  # steps between two checks for an explosion

Place = tuple[float, float]


@dataclass(frozen=True, eq=False)
class Run:
    """The result of simulate.

    minutes has one entry per step and starts at 0, records has the shape
    (steps, points), dt is in seconds. exploded_at is None for a healthy run.
    """

    minutes: Array
    records: Array
    dt: float
    exploded_at: float | None
    eta: Array


def _cell_size(floor: SeaFloor) -> tuple[Array, float]:
    """East-west size of the cells per row, and north-south size, in metres."""
    dy = R * math.radians(floor.spacing)
    return dy * np.cos(np.radians(floor.lat)), dy


def step_limit(floor: SeaFloor) -> float:
    """The largest stable time step in seconds (the CFL condition)."""
    dx, dy = _cell_size(floor)
    return 1 / math.sqrt((G * floor.depth * (1 / dx[:, None] ** 2 + 1 / dy**2)).max())


def _damping(shape: tuple[int, int], spacing: float) -> Array:
    """1 inside, a little less near the border, so that waves leave the map."""
    width = round(SPONGE_DEGREES / spacing)
    rows, columns = (np.minimum(np.arange(n), n - 1 - np.arange(n)) for n in shape)
    distance = np.minimum(rows[:, None], columns)
    inward = np.clip((width - distance) / width, 0, None)
    return 1 - SPONGE_STRENGTH * inward**2


def simulate(
    floor: SeaFloor,
    eta0: ArrayLike,
    hours: float,
    *,
    step_factor: float = 0.7,
    points: Sequence[Place] = (),
    sponge: bool = True,
    dtype: type = np.float32,
) -> Run:
    """Move the wave for some hours, starting from the raised surface eta0.

    The time step is step_factor * step_limit(floor). A run that explodes stops
    early and says when. Raises ValueError for a start of the wrong shape and
    for hours or step factors that are not positive.

    Cost: about 20 flops per cell and step.
    """
    eta = np.array(eta0, dtype=dtype)
    if eta.shape != floor.z.shape:
        raise ValueError(f"eta0 has the shape {eta.shape}, not {floor.z.shape}")
    if not (hours > 0 and step_factor > 0):
        raise ValueError("hours and step_factor must be positive")

    dt = step_factor * step_limit(floor)
    steps = math.ceil(hours * 3600 / dt)
    dx, dy = _cell_size(floor)
    cos_lat = np.cos(np.radians(floor.lat))
    cos_edge = np.cos(np.radians((floor.lat[1:] + floor.lat[:-1]) / 2))
    depth, sea = floor.depth, floor.sea

    # no flow through an edge with land on either side
    open_u = sea[:, 1:] & sea[:, :-1]
    open_v = sea[1:] & sea[:-1]
    depth_u = np.where(open_u, (depth[:, 1:] + depth[:, :-1]) / 2, 0)
    depth_v = np.where(open_v, (depth[1:] + depth[:-1]) / 2, 0)
    au = (G * dt / dx[:, None] * depth_u).astype(dtype)
    av = (G * dt / dy * depth_v * cos_edge[:, None]).astype(dtype)
    bx = (dt / dx)[:, None].astype(dtype)
    by = (dt / (dy * cos_lat))[:, None].astype(dtype)
    damping = _damping(eta.shape, floor.spacing).astype(dtype) if sponge else None

    u, v = np.zeros_like(au), np.zeros_like(av)
    cells = [cell_at(floor, lat, lon) for lat, lon in points]
    rows = np.array([j for j, _ in cells], dtype=int)
    columns = np.array([i for _, i in cells], dtype=int)
    records = np.zeros((steps + 1, len(cells)), dtype=dtype)
    records[0] = eta[rows, columns]

    # Buffers and views, made once: new arrays in every step would cost more
    # time than the arithmetic, above all with several runs side by side.
    work_u, work_v = np.empty_like(u), np.empty_like(v)
    west, east, south, north = eta[:, :-1], eta[:, 1:], eta[:-1], eta[1:]
    by_south, by_north = by[:-1], by[1:]

    # A flow belongs to the middle between two heights. The water starts at rest,
    # so half a step before the start it flows as much backwards as it will flow
    # forwards half a step after it. Zeros here would put the wave half a step
    # ahead of its time.
    u[:] = au * (east - west) / 2
    v[:] = av * (north - south) / 2

    done, exploded_at = steps, None
    with np.errstate(over="ignore", invalid="ignore"):
        for n in range(1, steps + 1):
            # u -= au * (east - west),  v -= av * (north - south)
            np.subtract(east, west, out=work_u)
            work_u *= au
            u -= work_u
            np.subtract(north, south, out=work_v)
            work_v *= av
            v -= work_v
            # what leaves one cell enters its neighbour
            np.multiply(bx, u, out=work_u)
            west -= work_u
            east += work_u
            np.multiply(by_south, v, out=work_v)
            south -= work_v
            np.multiply(by_north, v, out=work_v)
            north += work_v
            if damping is not None:
                eta *= damping
            records[n] = eta[rows, columns]
            # "not below" instead of "above": it also catches NaN
            if n % CHECK_EVERY == 0 and not np.abs(eta).max() < EXPLODED:
                done, exploded_at = n, n * dt / 60
                break
    return Run(
        minutes=np.arange(done + 1) * dt / 60,
        records=records[: done + 1],
        dt=dt,
        exploded_at=exploded_at,
        eta=eta,
    )


def per_minute(run: Run, minutes: int) -> Array:
    """The records at the minutes 0, 1, ... minutes - 1, shape (points, minutes)."""
    if run.minutes[-1] < minutes - 1:
        raise ValueError(f"the run ends after {run.minutes[-1]:.0f} minutes")
    at = np.arange(minutes)
    return np.array([np.interp(at, run.minutes, record) for record in run.records.T])


def first_arrival(record: ArrayLike, share: float = 0.1) -> int:
    """The first minute with a height above this share of the largest one."""
    size = np.abs(np.asarray(record))
    if not size.max() > 0:
        raise ValueError("the record is flat")
    return int(np.argmax(size > share * size.max()))


def _unit(place: Place) -> Array:
    lat, lon = np.radians(place)
    return np.array(
        [math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)]
    )


def great_circle(start: Place, end: Place, shares: ArrayLike) -> tuple[Array, Array]:
    """Latitudes and longitudes at shares (0 to 1) of the shortest way."""
    a, b = _unit(start), _unit(end)
    angle = math.acos(np.clip(a @ b, -1, 1))
    t = np.asarray(shares, dtype=float)[..., None]
    p = (np.sin((1 - t) * angle) * a + np.sin(t * angle) * b) / math.sin(angle)
    lat = np.degrees(np.arcsin(p[..., 2]))
    lon = np.degrees(np.arctan2(p[..., 1], p[..., 0])) % 360
    return lat, lon


def distance(start: Place, end: Place) -> float:
    """Length of the shortest way in metres."""
    return R * math.acos(np.clip(_unit(start) @ _unit(end), -1, 1))


def travel_time(floor: SeaFloor, start: Place, end: Place, pieces: int) -> float:
    """Minutes a wave needs along the great circle, cut into equal pieces.

    Each piece has the speed sqrt(g * depth) of its midpoint: the midpoint rule.
    """
    if pieces < 1:
        raise ValueError(f"pieces must be at least 1, not {pieces}")
    lat, lon = great_circle(start, end, (np.arange(pieces) + 0.5) / pieces)
    # MIN_DEPTH also where the way crosses an island
    depth = np.maximum(depth_along(floor, lat, lon), MIN_DEPTH)
    length = distance(start, end) / pieces
    return float((length / np.sqrt(G * depth)).sum() / 60)
