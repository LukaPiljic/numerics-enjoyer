"""The seven steps on the one map: numbers, Back and Next, addresses."""

import pytest
from conftest import STEPS, until

pytestmark = pytest.mark.e2e


def shown(page):
    return page.evaluate(
        """() => [...document.querySelectorAll('.story section')]
          .filter((s) => s.checkVisibility()).map((s) => s.id)"""
    )


def test_next_and_back_walk_through_the_seven_steps(page):
    assert shown(page) == ["alarm"]
    assert not page.locator("#back").is_visible()
    for section in STEPS[1:]:
        page.click("#next")
        assert shown(page) == [section]
        assert page.get_attribute(".rail [aria-current]", "href") == f"#{section}"
    page.click("#next")  # no dead end: on to the check with real data
    until(page, "document.getElementById('check').getBoundingClientRect().top < 200")
    for section in reversed(STEPS[:-1]):
        page.click("#back")
        assert shown(page) == [section]
    # Back is gone at the first step, the keyboard goes on with Next
    assert page.evaluate("document.activeElement.id") == "next"


def test_the_browser_goes_back_a_step(page):
    page.click("#next")
    page.click(".rail li a[href='#break']")
    page.go_back()
    page.wait_for_selector("#speed.now")
    page.go_back()
    page.wait_for_selector("#alarm.now")
    page.go_forward()
    page.wait_for_selector("#speed.now")


@pytest.mark.parametrize("section", STEPS)
def test_every_step_has_an_address(browser, address, section):
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.goto(f"{address}#{section}")
    page.wait_for_selector("html[data-ready]")
    assert shown(page) == [section]
    page.close()


def test_the_menu_leads_to_a_step(page):
    page.click(".nav-links a[href='#break']")
    assert shown(page) == ["break"]
    until(
        page, "Math.abs(document.querySelector('.story').offsetTop - 60 - scrollY) < 2"
    )


def test_a_step_is_announced(page):
    page.click("#next")
    assert page.inner_text("#step-now") == "Step 2 of 7: Speed"


def test_map_and_steps_keep_their_place(page):
    """Going on must not make the numbers jump."""
    places = set()
    for section in STEPS:
        page.click(f".rail li a[href='#{section}']")
        page.wait_for_timeout(150)
        places.add(
            page.evaluate(
                """() => Math.round(document.querySelector('.rail').offsetTop
                  - document.querySelector('.story').offsetTop)"""
            )
        )
    assert max(places) - min(places) <= 2, places


def test_no_step_looks_empty_on_the_left(page):
    sides = """() => {
      const now = document.querySelector('.story section.now');
      const height = (list) => {
        const boxes = [...list].map((e) => e.getBoundingClientRect())
          .filter((b) => b.height);
        return Math.max(...boxes.map((b) => b.bottom))
          - Math.min(...boxes.map((b) => b.top));
      };
      return [height(now.querySelectorAll('.words > *, .words > div > *')),
              height(now.querySelectorAll('.control, .note'))];
    }"""
    for section in STEPS:
        page.click(f".rail li a[href='#{section}']")
        tabs = ("hurry", "memory", "trust") if section == "break" else (None,)
        for tab in tabs:
            if tab:
                page.click(f"[data-tab={tab}]")
            words, control = page.evaluate(sides)
            assert words >= 0.75 * control, (section, tab, words, control)


def test_the_wave_rests_while_the_map_is_out_of_sight(page):
    page.click("#start")
    page.wait_for_timeout(500)
    page.evaluate(
        "document.getElementById('doors').scrollIntoView({behavior: 'instant'})"
    )
    page.wait_for_timeout(300)
    before = page.inner_text("#clock")
    page.wait_for_timeout(500)
    assert page.inner_text("#clock") == before
    page.evaluate("scrollTo({top: 0, behavior: 'instant'})")
    until(page, "t => document.getElementById('clock').textContent > t", arg=before)


def test_the_map_names_what_it_marks(browser, address):
    """Every text that is drawn on the map, on a wide and on a narrow screen."""
    for width, wanted in ((1280, {"buoy 1", "buoy 2", "buoy 3"}), (390, {"3 buoys"})):
        page = browser.new_page(viewport={"width": width, "height": 844})
        page.add_init_script(
            """window.texts = {}; // texts, the star and the buoys, with their boxes
            window.others = {};
            const pen = CanvasRenderingContext2D.prototype;
            const { fillText, beginPath, lineTo, closePath, arc } = pen;
            let corners = [];
            pen.fillText = function (text, x, y) {
              window.texts[text] = [x, y - 12, x + this.measureText(text).width, y + 3];
              return fillText.call(this, text, x, y);
            };
            pen.beginPath = function () { corners = []; return beginPath.call(this); };
            pen.lineTo = function (x, y) {
              corners.push([x, y]);
              return lineTo.call(this, x, y);
            };
            pen.closePath = function () { // only the star is closed
              const [x, y] = [0, 1].map((k) => corners.map((corner) => corner[k]));
              window.others.star =
                [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)];
              return closePath.call(this);
            };
            pen.arc = function (x, y, r, ...rest) {
              if (r < 4) window.others[`buoy at ${x}`] = [x - r, y - r, x + r, y + r];
              return arc.call(this, x, y, r, ...rest);
            };"""
        )
        page.goto(address)
        page.wait_for_selector("html[data-ready]")
        page.wait_for_timeout(200)
        texts = page.evaluate("window.texts")
        assert set(texts) == wanted | {"Hawaii", "Earthquake", "Japan"}
        others = page.evaluate("window.others")
        assert len(others) == 4  # the star and three buoys
        assert_free(texts | others, "Japan")
        for section in ("source", "break"):
            page.click(f".rail li a[href='#{section}']")
            page.wait_for_timeout(300)  # the maps have their new size
            page.evaluate("window.texts = {}; window.others = {}")
            page.click("#theme")  # draws every map again
            until(page, "'Japan' in window.texts")
            drawn = page.evaluate("({ ...window.texts, ...window.others })")
            assert_free(drawn, "Japan")
        page.close()


def assert_free(boxes, name):
    """Nothing else lies on this text. Boxes are left, top, right, bottom."""
    left, top, right, bottom = boxes[name]
    for other, (x0, y0, x1, y1) in boxes.items():
        apart = x1 <= left or right <= x0 or y1 <= top or bottom <= y0
        assert other == name or apart, (name, boxes[name], other, boxes[other])


def test_the_formulas_are_set_as_formulas(page):
    for section in ("speed", "ocean", "break", "source", "sure"):
        page.click(f".rail li a[href='#{section}']")
        box = page.locator(f"#{section} math").first.bounding_box()
        assert box["width"] > 40 and box["height"] > 15, section
    assert page.evaluate("document.fonts.check('20px \"Enjoyer Math\"', '√')")


def test_the_other_projects_stand_out_and_can_be_clicked(page):
    names = page.locator("#doors .project")
    assert names.all_inner_texts() == [
        "Numerics Explorer",
        "Numerics Simulator",
        "Numerics Predictor",
    ]
    colour = """name => {
      const probe = document.createElement('i');
      probe.style.color = `var(--${name})`;
      document.body.append(probe);
      const { color } = getComputedStyle(probe);
      probe.remove();
      return color;
    }"""
    look = "e => [getComputedStyle(e).color, Number(getComputedStyle(e).fontWeight)]"
    for name in names.all():
        assert name.evaluate(look) == [page.evaluate(colour, "project"), 700]
    in_step = page.locator("#speed .deeper b").first
    assert in_step.evaluate(look) == [page.evaluate(colour, "crest"), 700]
    for kind in ("project", "btn"):  # name and button lead to the start page
        links = page.locator(f"#doors a.{kind}")
        assert [link.get_attribute("href") for link in links.all()] == [
            "https://lukapiljic.github.io/numerics-explorer/",
            "https://lukapiljic.github.io/numerics-simulator/",
        ]
    # nothing that looks like a button but does nothing
    assert page.locator("#doors .btn").count() == 2
    assert page.locator("#doors .soon").all_inner_texts() == ["Coming soon"]
    assert page.locator("#doors .thumb svg > *").count() >= 3


def test_the_author_is_linked(page):
    link = page.locator(".made-by a")
    assert link.get_attribute("href") == "https://www.linkedin.com/in/luka-piljic/"
    assert link.get_attribute("aria-label")
