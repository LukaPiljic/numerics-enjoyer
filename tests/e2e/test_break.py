"""Section 5: every switch fails in its own way, and reset repairs it."""

import re

import pytest
from conftest import until

from enjoyer import export

pytestmark = pytest.mark.e2e


def test_hurry_explodes_and_reset_repairs(page, show):
    show("break")
    page.fill("#factor", "1.3")
    until(
        page,
        "document.getElementById('message').textContent.startsWith('Exploded after')",
        timeout=15_000,
    )
    # the page stays usable, and the healthy forecast goes on
    before = page.inner_text("#clock")
    page.wait_for_timeout(400)
    assert page.inner_text("#clock") != before
    page.click("#reset")
    assert page.inner_text("#message") == ""
    assert page.input_value("#factor") == "0.7"
    page.wait_for_timeout(1500)
    assert page.inner_text("#message") == ""


def test_the_limit_itself_is_stable(page, show):
    show("break")
    page.fill("#factor", "1")
    until(
        page, "document.getElementById('clock').textContent >= '06:00'", timeout=20_000
    )
    assert page.inner_text("#message") == ""


def test_save_memory_loses_half_the_wave(page, show):
    show("break")
    page.click("[data-tab=memory]")
    page.fill("#grid", "3")
    row = page.inner_text("#grid-table tr.on")
    assert "2°" in row
    assert export.facts()["hawaii_height_coarse"]["text"] in row


def test_trust_the_model_misses_the_truth(page, show):
    show("break")
    page.click("[data-tab=trust]")

    def result():
        text = page.inner_text("#trust-result")
        low, high, truth = map(float, re.findall(r"\d\.\d+", text))
        assert ("inside" in text) == (low <= truth <= high)
        return low <= truth <= high

    assert result()
    page.uncheck("#honest")
    assert not result()


def test_tabs_work_with_the_arrow_keys(page, show):
    show("break")
    page.focus("[data-tab=hurry]")
    page.keyboard.press("ArrowRight")
    assert page.get_attribute("[data-tab=memory]", "aria-selected") == "true"
    assert page.locator("#tab-memory").is_visible()
    assert not page.locator("#tab-hurry").is_visible()
