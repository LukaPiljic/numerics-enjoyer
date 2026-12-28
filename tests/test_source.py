"""Earthquakes, the patches they are built from, and the stored runs."""

import dataclasses
import shutil

import numpy as np
import pytest

from enjoyer import library, ocean, source, waves


def test_fourteen_patches_one_metre_high():
    f = ocean.load()
    assert len(source.PATCHES) == 14
    for k in range(14):
        assert source.patch(f, k).max() == pytest.approx(1, rel=0.02)


def test_uplift_is_linear_in_the_height():
    f = ocean.load()
    double = dataclasses.replace(source.STORY, height=2 * source.STORY.height)
    assert np.allclose(source.uplift(f, double), 2 * source.uplift(f, source.STORY))


def test_the_land_side_sinks():
    f = ocean.load()
    eta = source.uplift(f, source.STORY)
    _, up = np.unravel_index(eta.argmax(), eta.shape)
    _, down = np.unravel_index(eta.argmin(), eta.shape)
    assert eta.min() < 0 < eta.max()
    assert f.lon[down] < f.lon[up]


def test_land_is_not_raised():
    f = ocean.load()
    assert np.all(source.uplift(f, source.STORY)[~f.sea] == 0)
    assert np.all(source.patch(f, 0)[~f.sea] == 0)


def test_random_quakes_are_reproducible_and_in_range():
    a, b = (source.random_quake(np.random.default_rng(1)) for _ in range(2))
    assert a == b
    rng = np.random.default_rng(2)
    for quake in (source.random_quake(rng) for _ in range(200)):
        assert 36 <= quake.lat <= 40.5
        assert 142.9 <= quake.lon <= 143.8
        assert 2 <= quake.height <= 8
        assert 0.6 <= quake.length <= 1.6
        assert 0.4 <= quake.width <= 0.65


# --- the stored runs ------------------------------------------------------


def test_library_shapes():
    lib = library.load()
    assert lib.patches.shape == (14, 8, 660)
    assert lib.story.shape == (8, 660)
    assert lib.quakes.shape == (180, 8, 660)
    assert lib.parameters.shape == (180, 5)


def test_a_stale_library_is_refused(tmp_path):
    copy = tmp_path / "library.npz"
    shutil.copy(library.PATH, copy)
    with np.load(copy) as file:
        content = dict(file)
    content["key"] = np.array("something else")
    np.savez(copy, **content)
    with pytest.raises(library.StaleLibrary, match="scripts/make_library.py"):
        library.load(copy)


def test_the_story_arrives_when_it_should():
    story = library.load().story
    arrivals = [waves.first_arrival(record) for record in story[:3]]
    assert np.abs(np.subtract(arrivals, [26, 61, 65])).max() <= 4


def test_the_story_at_hawaii():
    hawaii = list(ocean.POINTS).index("hawaii")
    assert library.load().story[hawaii].max() == pytest.approx(0.18, abs=0.04)


def test_the_library_holds_the_quakes_it_names():
    rng = np.random.default_rng(1)
    expected = [dataclasses.astuple(source.random_quake(rng)) for _ in range(180)]
    assert np.allclose(library.load().parameters, expected)
