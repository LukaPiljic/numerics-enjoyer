"""The wave solver: on a flat ocean against theory, on the Pacific against
known arrival times."""

import dataclasses
import math
from functools import cache

import numpy as np
import pytest
from numpy.polynomial import legendre
from scipy.sparse import csr_array
from scipy.sparse.csgraph import dijkstra

from enjoyer import ocean, waves

EQUATOR = 80  # the middle row and column of the flat ocean


def flat_ocean(depth=4000.0):
    lat = (np.arange(161) - 80) * 0.25
    return ocean.SeaFloor(
        lon=180.0 + lat, lat=lat, z=np.full((161, 161), -depth), spacing=0.25
    )


def bump(floor, lat, lon, width):
    """A round hill of water, 1 m high (tests only)."""
    y = floor.lat[:, None] - lat
    x = (floor.lon - lon) * math.cos(math.radians(lat))
    return np.exp(-(x**2 + y**2) / width**2)


def run_flat(floor=None, **options):
    floor = floor or flat_ocean()
    eta0 = np.where(floor.sea, bump(floor, 0.0, 180.0, 1.0), 0.0)
    run = waves.simulate(floor, eta0, 1.8, sponge=False, dtype=np.float64, **options)
    return floor, eta0, run


def test_speed():
    _, _, run = run_flat(points=[(0.0, 185.0), (0.0, 190.0)])
    crest = run.minutes[run.records.argmax(axis=0)] * 60
    speed = math.radians(5.0) * ocean.R / (crest[1] - crest[0])
    assert speed == pytest.approx(math.sqrt(9.81 * 4000), rel=0.02)


def exact_error(spacing):
    """The largest error after 6 hours against a standing wave on an all-ocean
    sphere: a spherical harmonic of degree 3, which swings with the frequency
    sqrt(3 * 4 * g * depth) / R."""
    lat = np.arange(-90 + spacing / 2, 90, spacing)
    lon = np.arange(spacing / 2, 180, spacing)
    z = np.full((len(lat), len(lon)), -4000.0)
    floor = ocean.SeaFloor(lon=lon, lat=lat, z=z, spacing=spacing)
    y, x = np.radians(lat)[:, None], np.radians(lon)
    shape = np.sin(y) * np.cos(y) ** 2 * np.cos(2 * x)
    frequency = math.sqrt(12 * ocean.G * 4000) / ocean.R
    run = waves.simulate(floor, shape, 6, sponge=False, dtype=np.float64)
    exact = shape * math.cos(frequency * run.minutes[-1] * 60)
    return np.abs(run.eta - exact).max() / shape.max()


def test_error_against_an_exact_solution_falls_with_the_square_of_the_cells():
    coarse, fine = exact_error(4.0), exact_error(2.0)
    assert fine < 0.001
    assert coarse / fine == pytest.approx(4, rel=0.1)


def travelling_error(spacing):
    """The largest error of a hill that spreads for 1.6 hours on a sphere with
    4000 m of water, as a share of the wave. The exact wave is a sum of Legendre
    polynomials around the hill, each with its own frequency."""
    lat = np.arange(-5 + spacing / 2, 62, spacing)
    lon = np.arange(160 + spacing / 2, 240, spacing)
    z = np.full((len(lat), len(lon)), -4000.0)
    floor = ocean.SeaFloor(lon=lon, lat=lat, z=z, spacing=spacing)
    y, x = np.radians(lat)[:, None], np.radians(lon)
    y0, x0 = math.radians(28), math.radians(200)
    away = np.sin(y) * math.sin(y0) + np.cos(y) * math.cos(y0) * np.cos(x - x0)

    degrees = np.arange(121)
    nodes, weights = legendre.leggauss(300)
    hill = np.exp((nodes - 1) / math.radians(5) ** 2)
    parts = (degrees + 0.5) * (legendre.legvander(nodes, 120).T @ (weights * hill))
    frequency = np.sqrt(ocean.G * 4000 * degrees * (degrees + 1.0)) / ocean.R

    def exact(seconds):
        return legendre.legval(away, parts * np.cos(frequency * seconds))

    run = waves.simulate(floor, exact(0), 1.6, sponge=False, dtype=np.float64)
    wave = exact(run.minutes[-1] * 60)
    return np.abs(run.eta - wave).max() / np.abs(wave).max()


def test_a_travelling_wave_is_as_exact_as_the_standing_one():
    """It finds a wave that is right but half a step early, which the standing
    wave above hides: that one hardly moves at the end."""
    coarse, fine = travelling_error(1.0), travelling_error(0.5)
    assert fine < 0.005
    assert coarse / fine == pytest.approx(4, rel=0.15)


def test_no_water_is_lost():
    floor, eta0, run = run_flat()
    weight = np.cos(np.radians(floor.lat))[:, None]
    before, after = (eta0 * weight).sum(), (run.eta * weight).sum()
    assert abs(after - before) < 1e-10 * before


def test_mirror_symmetry():
    _, _, run = run_flat()
    assert np.abs(run.eta - run.eta[::-1]).max() < 1e-12


def test_land_stays_dry():
    floor = flat_ocean()
    floor.z[90:110, 90:120] = 100.0
    _, _, run = run_flat(floor)
    assert np.all(run.eta[~floor.sea] == 0)
    assert np.abs(run.eta[floor.sea]).max() > 0.01


def test_the_start_is_not_modified():
    floor = flat_ocean()
    eta0 = bump(floor, 0.0, 180.0, 1.0)
    copy = eta0.copy()
    waves.simulate(floor, eta0, 0.2)
    assert np.array_equal(eta0, copy)


def test_the_sponge_swallows_the_wave():
    floor = flat_ocean()
    eta0 = bump(floor, 0.0, 180.0, 1.0)
    # long enough for the slowest corner, and all of the sea instead of its
    # highest point, which jumps by a third from one moment to the next
    open_sea = waves.simulate(floor, eta0, 11.0)
    walls = waves.simulate(floor, eta0, 11.0, sponge=False)
    assert np.linalg.norm(open_sea.eta) < 0.1 * np.linalg.norm(walls.eta)
    assert np.abs(open_sea.eta).max() < 0.1 * np.abs(walls.eta).max()


@pytest.mark.parametrize("hours, factor", [(0, 0.7), (1, 0)])
def test_rejects_nonsense(hours, factor):
    floor = flat_ocean()
    with pytest.raises(ValueError):
        waves.simulate(floor, np.zeros(floor.z.shape), hours, step_factor=factor)


# --- on the Pacific -------------------------------------------------------

QUAKE = (37.2, 143.5)


@cache
def pacific():
    return ocean.coarsen(ocean.load(), 2)


def story_uplift(floor):
    def hill(lon):
        x = (floor.lon - lon) * math.cos(math.radians(QUAKE[0])) / 0.5
        return np.exp(-(x**2 + (floor.lat[:, None] - QUAKE[0]) ** 2))

    return np.where(floor.sea, 5.0 * hill(143.5) - 1.25 * hill(142.2), 0.0)


@cache
def story_records():
    points = [ocean.POINTS["21418"], ocean.POINTS["hawaii"]]
    run = waves.simulate(pacific(), story_uplift(pacific()), 11, points=points)
    return waves.per_minute(run, 660)


def test_records_have_one_value_per_minute():
    assert story_records().shape == (2, 660)


def test_first_arrival_at_the_first_buoy():
    assert 20 <= waves.first_arrival(story_records()[0]) <= 32


def test_arrival_at_hawaii():
    assert 430 <= waves.first_arrival(story_records()[1]) <= 465


def test_too_large_a_step_explodes():
    f = pacific()
    eta0 = story_uplift(f)
    assert waves.simulate(f, eta0, 4, step_factor=1.0).exploded_at is None
    assert waves.simulate(f, eta0, 4, step_factor=1.2).exploded_at < 180


def test_travel_time_agrees_with_the_simulation():
    minutes = waves.travel_time(pacific(), QUAKE, ocean.POINTS["hawaii"], 256)
    assert minutes == pytest.approx(448, rel=0.07)


def fastest_times(floor, start):
    """Minutes to every cell on the fastest way instead of the straight one:
    the shortest path in a graph of cells up to four rows and columns apart."""
    ny, nx = floor.z.shape
    number = np.arange(ny * nx).reshape(ny, nx)
    deep = np.maximum(floor.depth, ocean.MIN_DEPTH)
    slowness = np.where(floor.sea, 1 / np.sqrt(ocean.G * deep), np.inf)
    step = ocean.R * math.radians(floor.spacing)
    links = []
    for a, b in ((a, b) for a in range(5) for b in range(-4, 5) if a > 0 or b > 0):
        if math.gcd(a, abs(b)) > 1:
            continue
        j = np.arange(ny - a)[:, None]
        i = np.arange(max(0, -b), nx - max(0, b))
        shares = np.linspace(0, 1, 5)
        way = [slowness[j + round(a * s), i + round(b * s)] for s in shares]
        east = b * np.cos(np.radians(floor.lat[j] + a * floor.spacing / 2))
        cost = np.mean(way, axis=0) * step * np.hypot(a, east) / 60
        ok = np.isfinite(cost)
        links.append((cost[ok], number[j, i][ok], number[j + a, i + b][ok]))
    cost, here, there = map(np.concatenate, zip(*links, strict=True))
    graph = csr_array((cost, (here, there)), shape=(ny * nx, ny * nx))
    first = number[ocean.cell_at(floor, *start)]
    return dijkstra(graph, directed=False, indices=first).reshape(ny, nx)


def test_the_wave_is_faster_than_the_straight_line():
    """Section 3 says why: detours through deep water, and a start at the edge
    of the raised area."""
    floor, hawaii = pacific(), ocean.POINTS["hawaii"]
    straight = waves.travel_time(floor, QUAKE, hawaii, 256)
    times = fastest_times(floor, hawaii)
    middle = times[ocean.cell_at(floor, *QUAKE)]
    raised = story_uplift(floor)
    edge = times[raised > 0.1 * raised.max()].min()
    simulated = waves.first_arrival(story_records()[1])
    assert edge + 2 < middle < straight - 10
    assert simulated == pytest.approx(edge, abs=5)


def test_travel_time_follows_the_midpoint_rule():
    """Along the equator over a floor that falls evenly from 1 to 5 km the time
    is an integral with a known value: half the pieces, four times the error."""
    flat = flat_ocean()
    depth = 3000 + 200 * (flat.lon - 180)
    floor = dataclasses.replace(flat, z=np.tile(-depth, (161, 1)))
    start, end = (0.0, 170.0), (0.0, 190.0)
    one = waves.travel_time(floor, start, end, 1)
    middle = waves.distance(start, end) / math.sqrt(ocean.G * 3000) / 60
    assert one == pytest.approx(middle, rel=1e-6)
    metres = waves.distance(start, end) / 4000  # for one metre of depth
    seconds = 2 * (math.sqrt(5000) - math.sqrt(1000)) * metres / math.sqrt(ocean.G)
    times = [waves.travel_time(floor, start, end, n) for n in (16, 32, 64)]
    errors = [seconds / 60 - time for time in times]
    assert errors[0] / errors[1] == pytest.approx(4, rel=0.05)
    assert errors[1] / errors[2] == pytest.approx(4, rel=0.05)


def test_travel_time_settles():
    coarse, fine = (
        waves.travel_time(pacific(), QUAKE, ocean.POINTS["hawaii"], n)
        for n in (128, 256)
    )
    assert abs(coarse - fine) < 0.01 * fine


def test_travel_time_rejects_nonsense():
    with pytest.raises(ValueError, match="pieces"):
        waves.travel_time(pacific(), QUAKE, ocean.POINTS["hawaii"], 0)
