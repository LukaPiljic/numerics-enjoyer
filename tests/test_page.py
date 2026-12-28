"""The structure of the page: ten sections, one heading each."""

import re
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).parents[1]
SECTIONS = [
    "alarm",
    "speed",
    "ocean",
    "race",
    "break",
    "source",
    "sure",
    "check",
    "why",
    "doors",
]


class _Sections(HTMLParser):
    """Collects the id of every <section> and counts the h1/h2 inside it."""

    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str | None] = []
        self.headings: list[int] = []
        self.inside = False

    def handle_starttag(self, tag, attrs):
        if tag == "section":
            self.inside = True
            self.ids.append(dict(attrs).get("id"))
            self.headings.append(0)
        elif tag in ("h1", "h2") and self.inside:
            self.headings[-1] += 1

    def handle_endtag(self, tag):
        if tag == "section":
            self.inside = False


def _parse(path: str) -> _Sections:
    parser = _Sections()
    parser.feed((ROOT / path).read_text(encoding="utf-8"))
    return parser


def section_ids(path: str) -> list[str | None]:
    return _parse(path).ids


def headings_per_section(path: str) -> list[int]:
    return _parse(path).headings


def test_the_ten_sections_in_order():
    assert section_ids("web/index.html") == SECTIONS


def test_the_maths_font_has_every_sign_of_the_formulas():
    """The font is cut down to the signs listed in docs/COPIED.md."""
    copied = (ROOT / "docs/COPIED.md").read_text(encoding="utf-8")
    signs = set(re.search(r"--text='([^']+)'", copied)[1])
    html = (ROOT / "web/index.html").read_text(encoding="utf-8")
    formulas = re.findall(r"<math.*?</math>", html, re.S)
    assert len(formulas) >= 5
    for formula in formulas:
        used = set(unescape(re.sub(r"<[^>]+>", "", formula)))
        assert used - {"\n"} <= signs, used - signs


def test_every_section_has_one_heading():
    assert headings_per_section("web/index.html") == [1] * 10
