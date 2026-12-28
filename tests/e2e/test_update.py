"""A reader who comes back after the page has changed."""

import functools
import http.server
import os
import shutil
import threading
import time

import pytest
from conftest import ROOT, _Quiet, load_build_site

pytestmark = pytest.mark.e2e


def test_a_returning_reader_never_gets_old_styles_or_scripts(browser, tmp_path):
    """Browsers keep files for a while without asking whether they are current."""
    build_site = load_build_site()
    old_web = shutil.copytree(ROOT / "web", tmp_path / "web")
    (old_web / "page.css").write_text(":root { --edition: old }", encoding="utf-8")
    map_js = old_web / "js/map.js"
    map_js.write_text(
        map_js.read_text(encoding="utf-8") + "\nwindow.oldMap = true;\n",
        encoding="utf-8",
    )
    for file in old_web.rglob("*"):
        os.utime(file, (1.6e9, 1.6e9))  # old files are kept the longest

    site = tmp_path / "site"
    handler = functools.partial(_Quiet, directory=site)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}/"
    context = browser.new_context()
    page = context.new_page()
    edition = "getComputedStyle(document.documentElement).getPropertyValue('--edition')"

    build_site.WEB = old_web
    build_site.build(site)
    # an hour ago: servers compare whole seconds, and both builds may fall into one
    hour_ago = time.time() - 3600
    os.utime(site / "index.html", (hour_ago, hour_ago))
    page.goto(address)
    page.wait_for_selector("html[data-ready]")
    assert page.evaluate(edition).strip() == "old" and page.evaluate("window.oldMap")

    build_site.WEB = ROOT / "web"
    build_site.build(site)
    page.goto("about:blank")
    page.goto(address)
    page.reload()
    page.wait_for_selector("html[data-ready]")
    assert page.evaluate(edition).strip() == ""
    assert not page.evaluate("window.oldMap")
    context.close()
    server.shutdown()


def test_every_own_file_is_asked_for_with_its_version(browser, address):
    page = browser.new_page()
    asked = []
    page.on("request", lambda request: asked.append(request.url))
    page.goto(address)
    page.wait_for_selector("html[data-ready]")
    files = [url for url in asked if ".css" in url or ".js" in url or "/data/" in url]
    assert len(files) >= 15
    assert len({url.partition("?v=")[2] for url in files}) == 1, files
    assert "?v=" in files[0]
    page.close()
