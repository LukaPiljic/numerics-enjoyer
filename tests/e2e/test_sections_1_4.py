"""Speed, pieces and the race."""

import re

import pytest

from enjoyer import export

pytestmark = pytest.mark.e2e


def fact(name):
    return export.facts()[name]["text"]


def test_speed(page, show):
    show("speed")
    assert page.inner_text("#speed-value") == f"{fact('speed_4000_kmh')} km/h"
    assert page.inner_text("#speed-like") == "an airliner"
    page.fill("#depth", "50")
    assert page.inner_text("#speed-value") == "80 km/h"
    assert page.inner_text("#speed-like") == "a car"
    page.fill("#depth", "1000")
    assert page.inner_text("#speed-like") == "a propeller plane"


def test_pieces(page, show):
    show("ocean")
    assert page.inner_text("#travel-value") == f"{fact('travel_time_1')} min"
    page.fill("#pieces", "8")
    assert page.inner_text("#pieces-value") == "256 pieces"
    assert page.inner_text("#travel-value") == f"{fact('travel_time_256')} min"


def test_race(page, show):
    show("race")
    page.wait_for_selector("#race-times", timeout=60_000)
    assert int(page.inner_text("#race-times").replace(",", "")) > 100
    assert re.match(r"11 hours of ocean in \d", page.inner_text("#race-result"))
    page.click("#race-again")
    page.wait_for_selector("#race-times", state="detached")
    page.wait_for_selector("#race-times", timeout=60_000)


@pytest.mark.parametrize(
    "section, slider, output",
    [("speed", "#depth", "#depth-value"), ("ocean", "#pieces", "#pieces-value")],
)
def test_sliders_work_with_the_arrow_keys(page, show, section, slider, output):
    show(section)
    before = page.inner_text(output)
    page.focus(slider)
    page.keyboard.press("ArrowRight")
    assert page.inner_text(output) != before


def test_a_race_that_is_left_does_not_seem_to_go_on(page, show):
    show("race")
    show("break")
    assert page.inner_text("#race-result") != "Computing …"
