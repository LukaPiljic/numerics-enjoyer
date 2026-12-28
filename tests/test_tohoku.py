import numpy as np
import pytest

from enjoyer import forecast, library, ocean, tohoku


def test_records_are_complete_and_calm_before_the_earthquake():
    records = tohoku.records()
    assert set(records) == {"21418", "21401", "21413", "51407", "46404", "46411"}
    for heights in records.values():
        assert heights.shape == (961,)
        assert np.isfinite(heights).all()
        assert abs(np.median(heights[:60])) < 0.02
        assert np.abs(heights).max() < 3


def test_the_wave_reaches_the_nearest_buoy_in_half_an_hour():
    heights = tohoku.records()["21418"][60:]
    first = np.flatnonzero(heights[15:] > 0.1 * heights.max())[0] + 15
    assert 15 < first < 40


@pytest.mark.parametrize("shift", [-25, 0, 7, 40])
def test_best_shift_finds_a_known_shift(shift):
    minutes = np.arange(660)
    wave = np.exp(-(((minutes - 300) / 12) ** 2)) - 0.5 * np.exp(
        -(((minutes - 330) / 15) ** 2)
    )
    assert tohoku.best_shift(np.roll(wave, shift), wave, (230, 410)) == shift


def test_arrival_errors_are_below_twenty_minutes():
    results = tohoku.check()
    assert [r.station for r in results] == list(tohoku.COMPARED)
    for result in results:
        assert abs(result.arrival_error) < 20


def test_the_results_on_the_page():
    """The outcome of the one run after the rule was fixed."""
    results = tohoku.check()
    assert [r.arrival_error for r in results] == [9, 9, 8]
    crests = [r.crest_error for r in results]
    assert crests == pytest.approx([-0.21, 0.04, -0.02], abs=0.01)
    assert [r.inside for r in results] == pytest.approx([0.525, 0.20, 0.24], abs=0.01)


def test_the_range_holds_ninety_percent_of_a_normal_distribution():
    near = np.array([tohoku.records()[name][60:720] for name in ocean.STATIONS])
    patches = library.load().patches
    fit = forecast.fit_source(patches[:, :3], near, minutes=90, start=15, prior_sd=4.0)
    for result in tohoku.check():
        point = list(ocean.POINTS).index(tohoku.COMPARED[result.station])
        # from the arrival on: before it nothing moves
        after = slice(result.window[0] - tohoku.WINDOW[0], result.window[1])
        weights = patches[:, point, after]
        sd = np.sqrt(np.einsum("at,ab,bt->t", weights, fit.cov, weights))
        width = (result.high - result.low)[after]
        assert np.mean(width / sd) == pytest.approx(2 * 1.645, rel=0.1)


def test_the_share_inside_counts_both_sides():
    for result in tohoku.check():
        start = result.window[0] - tohoku.WINDOW[0]
        after = slice(start, result.window[1])
        middle, half = (result.low + result.high) / 2, (result.high - result.low) / 2
        off = np.abs(result.measured[: len(middle)] - middle)
        assert result.inside == pytest.approx(np.mean((off <= half)[after]), abs=1e-9)
        assert result.crest_error == pytest.approx(
            result.predicted[slice(*result.window)].max()
            / result.measured[slice(*result.window)].max()
            - 1
        )
