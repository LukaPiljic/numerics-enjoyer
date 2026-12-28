"""The sea floor: size, known depths, coarser grids."""

import numpy as np
import pytest

from enjoyer import ocean


def test_shape_and_sea_share():
    f = ocean.load()
    assert f.z.shape == (536, 1440)
    assert 0.72 < f.sea.mean() < 0.78


@pytest.mark.parametrize(
    "key, depth",
    [("21418", 5728), ("21401", 5258), ("21413", 5877), ("hawaii", 4792)],
)
def test_known_depths(key, depth):
    f = ocean.load()
    assert -f.z[ocean.cell_at(f, *ocean.POINTS[key])] == pytest.approx(depth, abs=200)


def test_coarsen_keeps_the_mean():
    f = ocean.load()
    assert ocean.coarsen(f, 8).z.mean() == pytest.approx(f.z.mean(), abs=1e-6)


def test_coarsen_drops_what_does_not_fit():  # 536 / 16 is not whole
    assert ocean.coarsen(ocean.load(), 16).z.shape == (33, 90)


def test_coarsen_rejects_nonsense():
    with pytest.raises(ValueError, match="k"):
        ocean.coarsen(ocean.load(), 0)


def test_coarse_cells_sit_in_the_middle_of_the_fine_ones():
    f = ocean.load()
    c = ocean.coarsen(f, 2)
    assert c.spacing == 0.25
    assert c.lat[0] == pytest.approx(f.lat[:2].mean())
    assert c.lon[-1] == pytest.approx(f.lon[-2:].mean())


def test_all_points_lie_in_deep_water():
    # Crescent City's point sits on the continental slope, in 754 m
    f = ocean.load()
    for lat, lon in ocean.POINTS.values():
        assert f.depth[ocean.cell_at(f, lat, lon)] > 500


def test_cell_at_rejects_places_outside_the_map():
    with pytest.raises(ValueError, match="outside"):
        ocean.cell_at(ocean.load(), 10.0, -150.0)  # longitudes are 120 to 300


def test_depth_is_zero_on_land_and_at_least_20_m_at_sea():
    f = ocean.load()
    assert np.all(f.depth[~f.sea] == 0)
    assert f.depth[f.sea].min() == ocean.MIN_DEPTH


def test_depth_along_is_exact_in_the_cell_centres():
    f = ocean.load()
    j, i = ocean.cell_at(f, *ocean.POINTS["hawaii"])
    assert ocean.depth_along(f, f.lat[j], f.lon[i]) == pytest.approx(f.depth[j, i])
    between = ocean.depth_along(f, f.lat[j], (f.lon[i] + f.lon[i + 1]) / 2)
    assert between == pytest.approx(f.depth[j, i : i + 2].mean())
