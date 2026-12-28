"""Slow and broken connections, hasty readers, and coming back."""

import re

import pytest
from conftest import until

pytestmark = pytest.mark.e2e


@pytest.fixture
def fresh(browser):
    """An empty page whose errors are collected in page.errors."""
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    page = context.new_page()
    page.errors = []
    page.on("pageerror", lambda error: page.errors.append(str(error)))
    yield page
    context.close()


def delay(page, name, seconds):
    def handler(route):
        page.wait_for_timeout(1000 * seconds)
        route.continue_()

    page.route(re.compile(name), handler)


@pytest.mark.parametrize("late", ["seafloor.bin", "story.js"])
def test_a_click_on_start_while_loading_is_not_lost(fresh, address, late):
    delay(fresh, late, 1.5)
    fresh.goto(address, wait_until="commit")
    fresh.click("#start")
    assert fresh.inner_text("#start") == "Loading …"
    fresh.wait_for_selector("html[data-ready]")
    until(fresh, "document.getElementById('clock').textContent > '00:20'")
    assert fresh.inner_text("#start") == "Start again"
    assert not fresh.errors


@pytest.mark.parametrize(
    "broken", ["seafloor.bin", "facts.json", "story.js", "worker.js"]
)
def test_if_a_file_does_not_arrive_text_and_picture_remain(fresh, address, broken):
    fresh.route(re.compile(broken), lambda route: route.abort())
    fresh.goto(address)
    fresh.wait_for_selector("html:not(.js)", timeout=5000)
    assert fresh.locator(".still").is_visible()
    assert fresh.locator("#speed h2").is_visible()
    assert not fresh.locator("#start").is_visible()
    assert not fresh.locator(".control").first.is_visible()


@pytest.mark.parametrize(
    "name, body",
    [("seafloor.bin", b""), ("quakes.bin", b"half"), ("tohoku.json", b"[]")],
)
def test_a_damaged_file_does_not_become_a_wrong_ocean(fresh, address, name, body):
    fresh.route(re.compile(name), lambda route: route.fulfill(body=body))
    fresh.goto(address)
    fresh.wait_for_selector("html:not(.js)", timeout=5000)
    assert fresh.locator(".still").is_visible()


def test_only_the_scripts_of_the_page_run(fresh, address):
    """The Content-Security-Policy: a foreign script in the page stays dead."""
    fresh.goto(address)
    fresh.wait_for_selector("html[data-ready]")
    fresh.evaluate(
        """() => {
          const image = document.createElement('img');
          image.setAttribute('onerror', 'window.attacked = true');
          image.src = 'nothing.png';
          const script = document.createElement('script');
          script.textContent = 'window.attacked = true';
          document.body.append(image, script);
        }"""
    )
    fresh.wait_for_timeout(500)
    assert not fresh.evaluate("window.attacked")


def test_a_hasty_reader_leaves_one_healthy_run(fresh, address):
    fresh.goto(address)
    fresh.wait_for_selector("html[data-ready]")
    fresh.evaluate(
        """async () => {
          const wait = (ms) => new Promise((done) => setTimeout(done, ms));
          const ids = ['alarm', 'race', 'break', 'source', 'sure', 'check', 'doors'];
          for (let n = 0; n < 60; n++) {
            const id = ids[(n * 5) % ids.length];
            const step = document.querySelector(`.rail li a[href="#${id}"]`);
            if (step) step.click();
            else document.getElementById(id).scrollIntoView({behavior: 'instant'});
            const buttons = document.querySelectorAll(`#${id} button`);
            [...buttons].filter((b) => b.checkVisibility()).forEach((b) => b.click());
            await wait(n % 7 === 0 ? 120 : 15);
          }
        }"""
    )
    fresh.click(".rail li a[href='#alarm']")
    fresh.wait_for_timeout(300)
    fresh.click("#start")
    fresh.wait_for_timeout(1500)
    assert "00:30" < fresh.inner_text("#clock") < "02:30"  # 40 minutes a second
    assert fresh.get_attribute("#card", "data-show") == "map"
    assert not fresh.errors


def test_several_sightings_of_the_map_at_once(fresh, address):
    """A busy browser reports "left the screen" and "came back" together: the last
    one counts."""
    fresh.add_init_script(
        """window.IntersectionObserver = class {
          constructor(callback) { window.report = callback; }
          observe() {}
        };"""
    )
    fresh.goto(address)
    fresh.wait_for_selector("html[data-ready]")
    fresh.click("#start")
    fresh.evaluate("report([{isIntersecting: false}, {isIntersecting: true}])")
    before = fresh.inner_text("#clock")
    until(fresh, "t => document.getElementById('clock').textContent > t", arg=before)
    fresh.evaluate("report([{isIntersecting: true}, {isIntersecting: false}])")
    fresh.wait_for_timeout(200)
    before = fresh.inner_text("#clock")
    fresh.wait_for_timeout(400)
    assert fresh.inner_text("#clock") == before


def test_the_address_names_the_open_step(fresh, address):
    """Also after a visit to a section further down: a reload stays here."""
    fresh.goto(address)
    fresh.wait_for_selector("html[data-ready]")
    fresh.click(".rail li a[href='#sure']")
    fresh.click("#next")
    assert fresh.url.endswith("#check")
    fresh.click(".rail li a[href='#sure']")
    assert fresh.url.endswith("#sure")
    fresh.click(".rail li a[href='#sure']")  # twice the same is one entry
    fresh.go_back()
    assert fresh.url.endswith("#check")


def test_back_and_reload(fresh, address):
    fresh.goto(address + "#break")
    fresh.wait_for_selector("html[data-ready]")
    until(fresh, "document.getElementById('card').dataset.show === 'pair'")
    fresh.goto("about:blank")
    fresh.go_back()
    fresh.wait_for_selector("html[data-ready]")
    until(fresh, "document.getElementById('clock').textContent > '00:20'")
    fresh.reload()
    fresh.wait_for_selector("html[data-ready]")
    until(fresh, "document.getElementById('clock').textContent > '00:20'")
    assert fresh.get_attribute("#card", "data-show") == "pair"
    assert not fresh.errors


def test_controls_used_while_loading_keep_their_value(fresh, address):
    delay(fresh, "seafloor.bin", 1.5)
    fresh.goto(address, wait_until="commit")
    fresh.wait_for_selector("#factor", state="attached")
    fresh.evaluate(
        """() => {
          const values = {depth: 1000, pieces: 5, factor: 1.3, grid: 2};
          for (const [id, value] of Object.entries(values)) {
            document.getElementById(id).value = value;
          }
          document.getElementById('honest').checked = false;
        }"""
    )
    fresh.wait_for_selector("html[data-ready]")
    assert fresh.inner_text("#depth-value") == "1,000 m"
    assert fresh.inner_text("#pieces-value") == "32 pieces"
    assert fresh.input_value("#factor") == "1.3"
    assert fresh.input_value("#grid") == "2"
    assert not fresh.is_checked("#honest")
