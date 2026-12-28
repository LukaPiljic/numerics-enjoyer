"""Finding the earthquake, and the decision."""

import re

import numpy as np
import pytest

from enjoyer import export

pytestmark = pytest.mark.e2e


def width(page):
    low, high = map(float, re.findall(r"\d\.\d+", page.inner_text("#source-range")))
    return high - low


def test_more_data_makes_the_range_narrower(page, show):
    show("source")
    early = width(page)
    assert "uplift is 0.0 metres" in page.get_attribute("#map", "aria-label")
    page.fill("#minutes", "120")
    assert page.inner_text("#minutes-value") == "120 minutes"
    assert width(page) < 0.5 * early


def test_the_slider_reacts_at_once(page, show):
    show("source")
    slowest = page.evaluate(
        """() => {
          const slider = document.getElementById('minutes');
          const times = [30, 60, 90, 120, 45, 75].map((minutes) => {
            slider.value = minutes;
            const begin = performance.now();
            slider.dispatchEvent(new Event('input'));
            return performance.now() - begin;
          });
          return Math.max(...times);
        }"""
    )
    assert slowest < 100  # ms


def test_the_real_earthquake_can_be_shown(page, show):
    show("source")
    picture = "document.getElementById('map').toDataURL()"
    before = page.evaluate(picture)
    page.click("#reveal")
    assert page.evaluate(picture) != before
    assert page.inner_text("#reveal") == "Hide the real earthquake"


def test_the_truth_is_hidden_before_the_choice(page, show):
    show("sure")
    assert "true wave" not in page.inner_text("#sure") + page.inner_text("#card")
    assert page.locator("#chance .truth-line").count() == 0
    page.click("#warn")
    assert "true wave" in page.inner_text("#answer")
    assert page.locator("#chance .truth-line").count() == 1


def use(page, quake):
    """Put a chosen earthquake on the page instead of a random one."""
    page.evaluate("k => document.getElementById('sure').dataset.quake = k", str(quake))
    page.click("#warn")
    page.click("#again")


CRESTS = export.choice_quakes()[:, 0] * export.UNIT
# the lowest of the high waves: the hardest one to write down
HIGH = int(np.argmin(np.where(CRESTS > export.THRESHOLD, CRESTS, 9)))
LOW = int(np.argmax(CRESTS <= export.THRESHOLD))


@pytest.mark.parametrize(
    "choice, quake, start",
    [
        ("warn", LOW, "A false alarm. It was still the right decision"),
        ("wait", LOW, "You were lucky."),
        ("warn", HIGH, "You warned, and it was needed."),
        ("wait", HIGH, "The wave came."),
    ],
)
def test_all_four_answers(page, show, choice, quake, start):
    show("sure")
    use(page, quake)
    page.click(f"#{choice}")
    answer = page.inner_text("#answer")
    assert answer.startswith(start)
    shown = float(re.search(r"The true wave was (\d\.\d+)", answer)[1])
    assert shown == pytest.approx(CRESTS[quake], abs=0.005)
    assert (shown > export.THRESHOLD) == (quake == HIGH)  # also as it is written
    page.click("#again")
    assert page.inner_text("#answer") == ""
    assert page.locator("#warn").is_visible()


def test_every_earthquake_is_an_open_decision_and_gets_a_fitting_answer(page, show):
    """After one hour a warning always pays off, after 90 minutes maybe not."""
    show("sure")
    small = 0
    for quake in range(len(CRESTS)):
        use(page, quake)
        chance = int(page.inner_text("#chance-value").removesuffix(" %"))
        assert 9 < chance < 95
        page.click("#longer")
        assert "90 minutes" in page.inner_text("#chance-note")
        chance = int(page.inner_text("#chance-value").removesuffix(" %"))
        page.click("#warn")
        answer = page.inner_text("#answer")
        if CRESTS[quake] <= export.THRESHOLD:
            assert ("right decision" in answer) == (chance > 9), (chance, answer)
            small += chance < 9
        page.click("#again")
    assert small  # the case happens


def test_the_next_earthquake_is_another_one(page, show):
    show("sure")
    seen = set()
    for _ in range(len(CRESTS)):
        page.click("#warn")
        seen.add(page.inner_html("#chance"))
        page.click("#again")
    assert len(seen) == len(CRESTS)


def test_the_check_shows_three_measured_and_computed_curves(page, show):
    show("check")
    assert page.locator("#check .measured:is(polyline)").count() == 3
    assert page.locator("#check .computed:is(polyline)").count() == 3
