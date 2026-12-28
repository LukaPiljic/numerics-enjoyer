"""The map, the clock, and what happens without JavaScript."""

import re

import pytest

pytestmark = pytest.mark.e2e

COLOURS = """id => {
  const c = document.getElementById(id);
  const data = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
  return new Set(new Uint32Array(data.buffer)).size;
}"""


def clock(page):
    hours, minutes = page.inner_text("#clock").split(":")
    return 60 * int(hours) + int(minutes)


def test_the_forecast_runs(page):
    assert clock(page) == 0
    page.click("#start")
    page.wait_for_timeout(1000)
    assert page.evaluate(COLOURS, "map") > 100
    first = clock(page)
    page.wait_for_timeout(500)
    assert 0 < first < clock(page)


def test_a_hidden_tab_pauses(page):
    page.click("#start")
    page.wait_for_timeout(500)
    hide = """hidden => {
      Object.defineProperty(document, 'hidden', {value: hidden, configurable: true});
      document.dispatchEvent(new Event('visibilitychange'));
    }"""
    page.evaluate(hide, True)
    page.wait_for_timeout(200)
    stopped = clock(page)
    page.wait_for_timeout(600)
    assert clock(page) == stopped
    page.evaluate(hide, False)
    page.wait_for_timeout(500)
    assert clock(page) > stopped


def test_leaving_a_section_ends_its_run(page, show):
    page.click("#start")
    page.wait_for_timeout(400)
    show("speed")
    assert clock(page) == 0
    page.wait_for_timeout(400)
    assert clock(page) == 0


def test_the_theme_button_recolours_the_map(page):
    corner = """() => [...document.getElementById('map').getContext('2d')
      .getImageData(600, 150, 1, 1).data].slice(0, 3)"""
    before = page.evaluate(corner)
    page.click("#theme")
    page.wait_for_timeout(100)
    after = page.evaluate(corner)
    assert sum(before) > 600 and sum(after) < 150


def test_without_javascript_the_text_and_a_picture_remain(browser, address):
    context = browser.new_context(java_script_enabled=False)
    page = context.new_page()
    page.goto(address)
    assert page.locator("main section h1, main section h2").count() == 10
    for heading in page.locator("main section h1, main section h2").all():
        assert heading.is_visible()
    assert page.locator(".still").is_visible()
    assert page.locator(".still").evaluate("image => image.naturalWidth") > 0
    assert page.get_by_text("It is not a forecast service.").is_visible()
    assert page.locator(".rail ol").bounding_box()["width"] > 700
    for button in ("#start", "#back", "#next"):  # nothing that does not work
        assert not page.locator(button).is_visible()
    context.close()


def test_without_workers_the_text_remains(browser, address):
    context = browser.new_context()
    context.add_init_script("delete window.Worker")
    page = context.new_page()
    page.goto(address)
    page.wait_for_selector("html:not(.js)")
    assert page.locator("#speed h2").is_visible()
    assert page.locator(".still").is_visible()
    assert not page.locator(".control").first.is_visible()
    context.close()


def test_the_map_names_the_time_for_screen_readers(page):
    assert re.search(
        r"0 hours after the earthquake", page.get_attribute("#map", "aria-label")
    )
