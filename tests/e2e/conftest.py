"""Builds the site once, serves it, and opens it in Chromium.

ENJOYER_CHROMIUM names a browser to use instead of Playwright's own.
ENJOYER_BROWSER is chromium (default), firefox or webkit.
"""

import functools
import http.server
import importlib.util
import os
import threading
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parents[2]


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def load_build_site():
    spec = importlib.util.spec_from_file_location(
        "build_site", ROOT / "scripts" / "build_site.py"
    )
    build_site = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build_site)
    return build_site


@pytest.fixture(scope="session")
def address(tmp_path_factory):
    site = load_build_site().build(tmp_path_factory.mktemp("e2e") / "site")
    handler = functools.partial(_Quiet, directory=site)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as playwright:
        name = os.environ.get("ENJOYER_BROWSER", "chromium")
        path = os.environ.get("ENJOYER_CHROMIUM") if name == "chromium" else None
        browser = getattr(playwright, name).launch(executable_path=path)
        yield browser
        browser.close()


def _collect(message, errors):
    # the hint about willReadFrequently comes from the tests reading pixels
    if message.type in ("error", "warning") and "getImageData" not in message.text:
        errors.append(message.text)


@pytest.fixture
def page(browser, address):
    """The page, ready to use. Any error in the console fails the test."""
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: _collect(message, errors))
    page.goto(address)
    page.wait_for_selector("html[data-ready]")
    yield page
    context.close()
    assert not errors


def until(page, condition, arg=None, timeout=10_000):
    """Wait for a condition in JavaScript. wait_for_function needs eval, which the
    page's Content-Security-Policy forbids."""
    for _ in range(timeout // 50):
        if page.evaluate(condition, arg):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"waited too long for {condition}")


STEPS = "alarm speed ocean race break source sure".split()


def go_to(page, section):
    """One of the seven steps with its number, the rest by scrolling."""
    if section in STEPS:
        page.click(f".rail li a[href='#{section}']")
        page.wait_for_selector(f"#{section}.now")
    else:
        page.evaluate(
            "id => document.getElementById(id).scrollIntoView({behavior: 'instant'})",
            section,
        )
    page.wait_for_timeout(200)


@pytest.fixture
def show(page):
    return lambda section: go_to(page, section)
