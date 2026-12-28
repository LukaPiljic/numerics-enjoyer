"""The source fit: exact cases, limits, SciPy, and honest error bars."""

import numpy as np
import pytest
import scipy.linalg

from enjoyer import forecast as fc
from enjoyer import library, ocean
from enjoyer.ocean import TARGETS

NAMES = list(ocean.POINTS)
HAWAII = NAMES.index("hawaii")
NOISE = 0.03


def patches():
    return library.load().patches


def stations(records):
    return records[..., :3, :]


def test_exact_data_gives_the_source_back():
    truth = np.random.default_rng(3).normal(1.0, 1.0, 14)
    data = np.tensordot(truth, stations(patches()), 1)
    fit = fc.fit_source(
        stations(patches()), data, 120, noise=1e-6, model_error=0, prior_sd=2
    )
    assert np.abs(fit.mean - truth).max() < 1e-4 * np.abs(truth).max()


def test_more_data_means_less_uncertainty():
    data = stations(library.load().story)
    traces = [
        np.trace(fc.fit_source(stations(patches()), data, m).cov)
        for m in (20, 30, 60, 120)
    ]
    assert traces == sorted(traces, reverse=True)


def test_before_any_wave_the_fit_is_the_prior():
    fit = fc.fit_source(stations(patches()), np.zeros((3, 660)), 5)
    assert np.allclose(np.diag(fit.cov), 4.0, rtol=0.05)
    assert np.allclose(fit.mean, 0)


def test_agrees_with_scipy():
    """The same estimate as an ordinary least squares problem: whitened data
    stacked on the whitened prior."""
    data = stations(library.load().story)
    minutes, model_error, prior_sd = 60, 0.2, 2.0
    A = stations(patches())[:, :, :minutes]
    y = data[:, :minutes]
    var = NOISE**2 + (model_error * np.abs(y).max(axis=1)) ** 2
    root = 1 / np.sqrt(5 * var)
    rows = (A * root[:, None]).reshape(14, -1).T
    prior = scipy.linalg.inv(
        scipy.linalg.cholesky(fc.prior_covariance(prior_sd), lower=True)
    )
    stacked = np.vstack([rows, prior])
    right = np.concatenate([(y * root[:, None]).ravel(), np.zeros(14)])
    expected = scipy.linalg.lstsq(stacked, right)[0]
    fit = fc.fit_source(stations(patches()), data, minutes)
    assert np.allclose(fit.mean, expected, rtol=1e-8, atol=1e-10)
    assert np.allclose(fit.cov, scipy.linalg.inv(stacked.T @ stacked), rtol=1e-7)


def test_the_start_is_left_out():
    """Whatever happens before `start` has no influence."""
    data = stations(library.load().story).copy()
    clean = fc.fit_source(stations(patches()), data, 60, start=15)
    data[:, :15] = 7.0
    shaken = fc.fit_source(stations(patches()), data, 60, start=15)
    assert np.array_equal(clean.mean, shaken.mean)


@pytest.mark.parametrize("minutes, start", [(0, 0), (661, 0), (10, 10)])
def test_rejects_nonsense(minutes, start):
    with pytest.raises(ValueError, match="minutes"):
        fc.fit_source(stations(patches()), np.zeros((3, 660)), minutes, start=start)


def test_samples_scatter_like_the_fit():
    fit = fc.fit_source(stations(patches()), stations(library.load().story), 60)
    draws = fc.source_samples(fit, np.random.default_rng(0), 20_000)
    assert np.allclose(draws.mean(axis=0), fit.mean, atol=0.05)
    assert np.allclose(np.cov(draws.T), fit.cov, atol=0.1)


def test_greens_law():
    assert fc.greens_law(0.2, 4792) == pytest.approx(0.94, abs=0.01)


def test_chance_above():
    assert fc.chance_above(np.array([0.1, 0.2, 0.3, 0.4]), 0.25) == 0.5


def test_warn_threshold():
    assert fc.warn(0.10) and not fc.warn(0.08)


# --- are the ranges honest? -------------------------------------------------


@pytest.mark.parametrize("minutes", [30, 45, 60, 90, 120])
def test_honest_ranges_are_honest(minutes):
    assert fc.coverage(minutes, model_error=0.2, prior_sd=2) >= 0.80


def test_the_range_leaves_out_five_percent_on_each_side():
    patches = library.load().patches
    story = library.load().story
    range_ = fc.crest_range(story[:3], HAWAII, 60, np.random.default_rng(1))
    fit = fc.fit_source(patches[:, :3], story[:3], 60)
    many = fc.crest_samples(patches[:, HAWAII], fit, np.random.default_rng(2), 20_000)
    below, above = np.mean(many < range_[0]), np.mean(many > range_[1])
    assert below == pytest.approx(0.05, abs=0.025)
    assert above == pytest.approx(0.05, abs=0.025)


def test_the_ranges_are_not_equally_good_everywhere():
    """The page says so: on a coast far from the axis of the wave the model errs
    more, and the average over the places hides it."""
    places = fc.coverage_by_place(60)
    assert list(places) == list(TARGETS)
    assert np.mean([*places.values()]) == pytest.approx(fc.coverage(60))
    assert min(places, key=places.get) == "crescent"
    assert 0.80 <= places["crescent"] < 0.95 <= places["hawaii"]


@pytest.mark.parametrize("minutes", [30, 60, 90, 120])
def test_ignoring_model_error_is_overconfident(minutes):
    assert fc.coverage(minutes, model_error=0, prior_sd=4) <= 0.70


def test_ignoring_model_error_is_overconfident_at_its_best_too():
    assert fc.coverage(45, model_error=0, prior_sd=4) <= 0.80


def test_the_story_shows_it():
    story = library.load().story
    data = stations(story) + np.random.default_rng(7).normal(0, NOISE, (3, 660))
    truth = story[HAWAII].max()
    rng = np.random.default_rng(8)
    low, high = fc.crest_range(data, HAWAII, 60, rng, model_error=0.2, prior_sd=2)
    assert low < truth < high
    low, _ = fc.crest_range(data, HAWAII, 60, rng, model_error=0, prior_sd=4)
    assert low > truth
