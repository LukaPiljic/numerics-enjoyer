"""Text is readable in both themes: the colours of the page against each other."""

import re
from pathlib import Path

import pytest

WEB = Path(__file__).parents[1] / "web"
CSS = "".join(
    (WEB / name).read_text(encoding="utf-8") for name in ("style.css", "page.css")
)
COLOURS = dict(
    (name, (light, dark))
    for name, light, dark in re.findall(
        r"--([\w-]+): light-dark\((#\w{6}), (#\w{6})\)", CSS
    )
)


def luminance(colour):
    parts = [int(colour[k : k + 2], 16) / 255 for k in (1, 3, 5)]
    linear = [
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts
    ]
    return sum(w * c for w, c in zip((0.2126, 0.7152, 0.0722), linear, strict=True))


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_contrast_of_known_colours():
    assert contrast("#000000", "#ffffff") == pytest.approx(21)


@pytest.mark.parametrize("theme", [0, 1], ids=["light", "dark"])
@pytest.mark.parametrize("ground", ["bg", "surface", "surface-2", "accent-soft"])
@pytest.mark.parametrize("text", ["fg", "muted", "accent-text", "orange-text"])
def test_text_is_readable(text, ground, theme):
    assert contrast(COLOURS[text][theme], COLOURS[ground][theme]) >= 4.5


@pytest.mark.parametrize("theme", [0, 1], ids=["light", "dark"])
def test_the_chosen_row_and_the_main_button_are_readable(theme):
    assert contrast(COLOURS["fg"][theme], COLOURS["accent-soft"][theme]) >= 4.5
    # the names of the other projects: small in links, large and bold on the cards
    assert contrast(COLOURS["crest"][theme], COLOURS["surface"][theme]) >= 4.5
    assert contrast(COLOURS["project"][theme], COLOURS["surface"][theme]) >= 3
    assert contrast(COLOURS["on-accent"][theme], COLOURS["accent-text"][theme]) >= 4.5


@pytest.mark.parametrize("theme", [0, 1], ids=["light", "dark"])
@pytest.mark.parametrize("wave", ["crest", "trough"])
@pytest.mark.parametrize("sea", ["shallow", "deep"])
def test_the_waves_stand_out_from_the_sea(wave, sea, theme):
    assert contrast(COLOURS[wave][theme], COLOURS[sea][theme]) >= 3
