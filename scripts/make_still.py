"""Draw web/still.webp, the picture for readers without JavaScript, and
docs/page.webp, the picture in the README.

    uv run python scripts/build_site.py && uv run python scripts/make_still.py

The page draws it itself: the wave five hours after the earthquake.
"""

import base64
import functools
import http.server
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


handler = functools.partial(Quiet, directory=ROOT / "site")
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    page.wait_for_selector("html[data-ready]")
    page.click("#start")
    page.wait_for_function("document.getElementById('clock').textContent >= '05:00'")
    url = page.evaluate("document.getElementById('map').toDataURL('image/webp', 0.85)")
    # Playwright writes PNG, the browser turns it into WebP
    shot = base64.b64encode(page.screenshot()).decode("ascii")
    screen = page.evaluate(
        """async (png) => {
          const image = new Image();
          image.src = `data:image/png;base64,${png}`;
          await image.decode();
          const canvas = document.createElement('canvas');
          [canvas.width, canvas.height] = [image.width, image.height];
          canvas.getContext('2d').drawImage(image, 0, 0);
          return canvas.toDataURL('image/webp', 0.85);
        }""",
        shot,
    )
    browser.close()
for path, data in {"web/still.webp": url, "docs/page.webp": screen}.items():
    file = ROOT / path
    file.write_bytes(base64.b64decode(data.split(",")[1]))
    print(f"{path}: {file.stat().st_size / 1000:.0f} kB")
