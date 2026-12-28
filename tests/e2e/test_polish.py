"""Small screens, no animation, the keyboard, the weight and slow devices."""

import re

import pytest
from conftest import STEPS, go_to, until

pytestmark = pytest.mark.e2e

SECTIONS = "alarm speed ocean race break source sure check why doors".split()

PLACES = """id => ['.story-map', `#${id} :is(h1, h2)`].map((name) => {
  const box = document.querySelector(name).getBoundingClientRect();
  return [box.top, box.bottom].map(Math.round);
})"""


@pytest.fixture
def opened(browser, address):
    """Opens the page with other settings than the usual ones."""
    contexts = []

    def open_page(width, height, **options):
        context = browser.new_context(
            viewport={"width": width, "height": height}, **options
        )
        contexts.append(context)
        page = context.new_page()
        page.goto(address)
        page.wait_for_selector("html[data-ready]")
        return page

    yield open_page
    for context in contexts:
        context.close()


@pytest.mark.parametrize(
    "width, height", [(360, 740), (390, 844), (768, 1024), (844, 390), (1280, 900)]
)
def test_no_sideways_scrolling_and_no_hidden_headings(opened, width, height):
    page = opened(width, height)
    page.evaluate("document.documentElement.style.scrollBehavior = 'auto'")
    for section in SECTIONS:
        go_to(page, section)
        assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
        # the heading is where one can see it, not below the map card
        visible = page.evaluate(
            """id => {
              const box = document.querySelector(`#${id} :is(h1, h2)`)
                .getBoundingClientRect();
              const top = document.elementFromPoint(box.left + 5, box.top + 5);
              return box.top > 0 && box.bottom < innerHeight
                && Boolean(top?.closest('h1, h2'));
            }""",
            section,
        )
        if section != "doors":  # the last one may sit anywhere on the screen
            assert visible, f"{section}: {page.evaluate(PLACES, section)}"


def test_turning_the_phone_keeps_the_map_in_shape(opened):
    page = opened(390, 844)
    page.set_viewport_size({"width": 844, "height": 390})
    page.wait_for_timeout(300)
    shape = page.evaluate(
        """() => {
          const c = document.getElementById('map');
          return [c.width / c.height, c.clientWidth / c.clientHeight];
        }"""
    )
    assert shape[0] == pytest.approx(shape[1], rel=0.02)
    go_to(page, "break")
    page.wait_for_timeout(800)  # smooth scrolling
    card = page.locator("#card").bounding_box()
    assert card["y"] >= 56 and card["y"] + card["height"] <= 390


def test_without_animation_the_reader_steps_through_stills(opened):
    page = opened(1280, 900, reduced_motion="reduce")
    assert page.inner_text("#clock") == "00:00"
    pictures = [page.evaluate("document.getElementById('map').toDataURL()")]
    for hour in (2, 4, 6, 8):
        page.click("#start")
        until(
            page,
            f"document.getElementById('clock').textContent.startsWith('0{hour}:0')",
        )
        pictures.append(page.evaluate("document.getElementById('map').toDataURL()"))
        page.wait_for_timeout(200)
        now = page.evaluate("document.getElementById('map').toDataURL()")
        assert now == pictures[-1]  # nothing moves
    assert len(set(pictures)) == 5
    page.click("#start")
    assert page.inner_text("#clock") == "00:00"
    running = "document.getAnimations().filter((a) => a.playState === 'running').length"
    assert page.evaluate(running) == 0


def test_without_animation_the_broken_run_still_explodes(opened):
    page = opened(1280, 900, reduced_motion="reduce")
    go_to(page, "break")
    page.fill("#factor", "1.3")
    until(
        page,
        "document.getElementById('message').textContent.startsWith('Exploded after')",
    )


def test_tab_reaches_every_control_in_order_with_a_visible_focus(page):
    wanted = page.evaluate(
        """() => [...document.querySelectorAll('a[href], button, input, summary')]
          .filter((e) => e.checkVisibility({visibilityProperty: true}))
          .filter((e) => e.tabIndex >= 0)
          .map((e, k) => (e.dataset.order = k))"""
    )
    reached = []
    for _ in wanted:
        page.keyboard.press("Tab")
        order, outline = page.evaluate(
            """() => {
              const e = document.activeElement;
              const style = getComputedStyle(e);
              return [Number(e.dataset.order),
                style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) >= 1];
            }"""
        )
        assert outline, page.evaluate("document.activeElement.outerHTML")
        reached.append(order)
    assert reached == wanted


def test_on_a_phone_the_focus_is_not_below_the_map(opened):
    page = opened(390, 844, reduced_motion="reduce")  # no smooth scrolling
    page.focus("#theme")
    seen = 0
    for section in STEPS:
        go_to(page, section)
        for _ in range(24):
            page.keyboard.press("Tab")
            page.wait_for_timeout(30)
            inside, hidden = page.evaluate(
                """() => {
                  const e = document.activeElement;
                  if (!e.closest('.story-text')) return [false, null];
                  const box = e.getBoundingClientRect();
                  const [x, y] = [box.left + box.width / 2, box.top + box.height / 2];
                  const top = document.elementFromPoint(x, y);
                  const free = e.contains(top) || top?.contains(e);
                  return [true, free ? null : e.outerHTML];
                }"""
            )
            assert hidden is None, section
            seen += inside
    assert seen >= 20


def test_the_first_load_is_below_one_megabyte(browser, address):
    context = browser.new_context()
    page = context.new_page()
    sizes = {}
    page.on("response", lambda r: sizes.__setitem__(r.url, len(r.body())))
    page.goto(address)
    page.wait_for_selector("html[data-ready]")
    page.wait_for_load_state("networkidle")
    assert all(url.startswith(address) for url in sizes)  # nothing from outside
    assert sum(sizes.values()) < 1_000_000
    context.close()


def test_a_slow_device_can_scroll_and_finishes_the_race(opened, browser):
    if browser.browser_type.name != "chromium":
        pytest.skip("only Chromium can slow the processor down")
    page = opened(390, 844)
    page.context.new_cdp_session(page).send(
        "Emulation.setCPUThrottlingRate", {"rate": 4}
    )
    go_to(page, "race")
    page.wait_for_timeout(800)  # smooth scrolling
    before = page.evaluate("scrollY")
    page.mouse.move(200, 600)
    page.mouse.wheel(0, 60)
    page.wait_for_timeout(400)
    assert page.evaluate("scrollY") > before
    page.wait_for_selector("#race-times", timeout=60_000)
    assert re.search(r"in \d", page.inner_text("#race-result"))


def test_without_animation_the_race_starts_with_the_earthquake(opened):
    page = opened(1280, 900, reduced_motion="reduce")
    go_to(page, "ocean")
    until(page, "document.getElementById('status').textContent.includes('piece')")
    page.evaluate(
        """() => {
          const status = document.getElementById('status');
          window.seen = [];
          new MutationObserver(() => window.seen.push(status.textContent))
            .observe(status, {childList: true, characterData: true, subtree: true});
          document.querySelector(".rail li a[href='#race']").click();
        }"""
    )
    until(page, "window.seen.includes('Hawaii reached')")
    assert page.evaluate("window.seen").index("computing …") >= 0


def test_turning_animation_off_stops_a_running_wave(opened):
    page = opened(1280, 900)
    page.click("#start")
    until(page, "document.getElementById('clock').textContent > '00:20'")
    page.emulate_media(reduced_motion="reduce")
    until(page, "document.getElementById('clock').textContent === '00:00'")
    page.wait_for_timeout(500)
    assert page.inner_text("#clock") == "00:00"
    page.click("#start")
    until(page, "document.getElementById('clock').textContent >= '02:00'")
