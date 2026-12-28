"""The files of the page: sizes, rounding, and that every number is a fact."""

import base64
import dataclasses
import hashlib
import importlib.util
import json
import re
from pathlib import Path

import numpy as np
import pytest

from enjoyer import export, library, ocean, source

ROOT = Path(__file__).parents[1]
# numbers with a unit that are no results of this project: the definition of the
# range (90 %) and historical numbers with their sources (section 9)
ALLOWED = {"90 %", "53 %"}


def _script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_site = _script("build_site")


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    return build_site.build(tmp_path_factory.mktemp("build") / "site")


def test_file_sizes(site):
    assert (site / "data/seafloor.bin").stat().st_size == 268 * 720 * 2
    assert (site / "data/records.bin").stat().st_size == 110_880
    assert (site / "data/story.bin").stat().st_size == 6 * 660 * 2


def test_records_survive_the_rounding(site):
    stored = np.fromfile(site / "data/records.bin", "<i2").reshape(14, 6, 660) * 1e-4
    assert np.abs(stored - library.load().patches[:, :6]).max() <= 0.5001e-4


def test_the_sea_floor_survives_the_rounding(site):
    stored = np.fromfile(site / "data/seafloor.bin", "<i2").reshape(268, 720)
    assert np.abs(stored - ocean.coarsen(ocean.load(), 2).z).max() <= 0.5


def test_every_fact_on_the_page_exists():
    html = (ROOT / "web/index.html").read_text(encoding="utf-8")
    used = set(re.findall(r'data-fact="([^"]+)"', html))
    assert used and used <= set(export.facts())


def test_no_fact_is_empty_in_the_built_page(site):
    html = (site / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"<(\w+)[^>]*\bdata-fact=[^>]*>\s*</\1>", html)
    assert "data-chapter" not in html


def test_facts_match_the_reference_numbers():
    value = {name: fact["value"] for name, fact in export.facts().items()}
    assert value["speed_4000_kmh"] == pytest.approx(713, abs=1)
    assert value["hawaii_arrival_hours"] == pytest.approx(7.5, abs=0.2)
    assert value["hawaii_distance_km"] == pytest.approx(6079, abs=5)
    assert value["hawaii_height_coarse"] < 0.65 * value["hawaii_height"]
    assert value["travel_time_256"] == pytest.approx(469, abs=10)
    assert 1e-6 < value["single_precision_error"] < 1e-5  # over all 11 hours
    assert value["warn_from"] == pytest.approx(1 / 11)
    assert value["hawaii_arrival_minutes"] == pytest.approx(448, abs=3)
    assert value["cells"] == 192_960


def test_the_page_says_what_a_finer_grid_would_change():
    facts = export.facts()
    rows = facts["grid_table"]["value"]
    assert [row[0] for row in rows] == [0.0625, 0.125, 0.25, 0.5, 1, 2]
    low, high = facts["fine_height_change"]["value"]
    assert 0 < low < high < 0.25
    assert rows[0][1] == pytest.approx(rows[1][1], rel=high)
    assert facts["fine_height_change"]["text"].endswith(" %")
    assert facts["fine_arrival_change"]["value"] <= 2


def test_the_words_about_large_cells_fit_the_numbers():
    """The slider goes from 0.25 to 2 degrees, the first and last map it shows."""
    html = (ROOT / "web/index.html").read_text(encoding="utf-8")
    heights = dict(export.facts()["grid_table"]["value"])
    assert "less than half as high as with the smallest" in html
    assert heights[2] < 0.5 * heights[0.25]


def test_an_outdated_comparison_with_the_fine_grid_is_noticed(tmp_path):
    old = tmp_path / "fine_grid.json"
    old.write_text('{"key": "of an older solver"}')
    with pytest.raises(library.StaleLibrary):
        export.fine_grid(old)


def test_no_number_with_a_unit_is_typed_by_hand():
    html = (ROOT / "web/index.html").read_text(encoding="utf-8")
    text = re.sub(r"<(script|style|svg)\b.*?</\1>|<!--.*?-->", " ", html, flags=re.S)
    text = re.sub(r"<[^>]+>", "|", text)
    typed = re.findall(r"\d[\d.,]*\s*(?:km/h|km|min|m|%)(?![\w])", text)
    assert set(typed) <= ALLOWED


def test_the_readme_has_the_current_numbers():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    facts = export.facts()
    late = facts["tohoku_arrival_errors"]["value"]
    crests = facts["tohoku_crest_errors"]["value"]
    for station, minutes in late.items():
        row = re.search(rf"^\| {station}, .*$", readme, re.M)[0]
        side = "early" if minutes > 0 else "late"  # the computed wave
        assert f"| {abs(minutes)} minutes too {side} |" in row
        error = crests[station]
        side = "high" if error > 0 else "low"
        assert f"| {abs(100 * error):.0f} % too {side} |" in row
    assert facts["tohoku_inside"]["text"] in readme
    assert f"about {facts['warn_from']['text']}" in readme


def test_the_policy_allows_the_two_scripts_of_the_page_and_no_others(site):
    html = (site / "index.html").read_text(encoding="utf-8")
    policy = re.search(r'Content-Security-Policy" content="([^"]+)"', html)[1]
    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    assert len(scripts) == 2 and policy.count("'sha256-") == 2
    assert "unsafe" not in policy and "http" not in policy
    # the policy stands before everything it is meant for
    assert html.index("Content-Security-Policy") < html.index("<script")
    # nothing the policy would block without a word
    assert not re.search(r"<[^>]+\s(?:style|on\w+)=", html)


def test_a_changed_download_is_an_error(tmp_path):
    fetch_data = _script("fetch_data")
    file, checksums = tmp_path / "a.txt", tmp_path / "raw.sha256"
    file.write_text("data")
    checksums.write_text(f"{hashlib.sha256(b'data').hexdigest()}  a.txt\n")
    fetch_data.verify(file, checksums)
    file.write_text("other data")
    with pytest.raises(RuntimeError):
        fetch_data.verify(file, checksums)


def test_unknown_facts_and_chapters_are_errors():
    with pytest.raises(KeyError):
        build_site.fill_facts('<b data-fact="nonsense"></b>', export.facts())
    with pytest.raises(KeyError):
        build_site.fill_links(
            '<a data-chapter="explorer 99">x</a>',
            {"explorer": {"live": True, "url": "", "chapters": {}}},
        )


def test_the_earthquakes_of_the_choice(site):
    rows = np.fromfile(site / "data/quakes.bin", "<i2").reshape(-1, 271) * 1e-4
    high = rows[:, 0] > export.THRESHOLD
    assert len(rows) >= 10
    assert high.sum() >= 4 and (~high).sum() >= 4  # both endings happen


def test_the_sentences_about_2011_say_what_was_found():
    assert export.arrival_sentence([9, 8]).endswith(
        "8 to 9 minutes later than computed"
    )
    assert "earlier" in export.arrival_sentence([-3, -3])
    assert "off by 1 to 4 minutes" in export.arrival_sentence([-1, 4])
    text = export.crest_sentence({"51407": -0.2, "46404": 0.04, "46411": -0.02})
    assert "20 % too low near Hawaii" in text and "4 % too high off Oregon" in text


def test_one_part_in_never_promises_too_much():
    assert export.one_part_in(5.8e-7) == "one part in 1,000,000"
    assert export.one_part_in(2e-6) == "one part in 100,000"


def test_the_curves_of_2011_are_complete(site):
    curves = json.loads((site / "data/tohoku.json").read_text(encoding="utf-8"))
    assert [c["station"] for c in curves] == ["51407", "46404", "46411"]
    for c in curves:
        assert len(c["measured"]) == len(c["predicted"]) == len(c["low"]) > 170
        assert all(a <= b for a, b in zip(c["low"], c["high"], strict=True))


def test_a_project_that_is_not_public_gets_no_link():
    links = {"predictor": {"live": False, "url": "u", "chapters": {"4.2": "s"}}}
    html = build_site.fill_links(
        '<a data-chapter="predictor 4.2">Error bars</a>', links
    )
    assert "href" not in html and "coming soon" in html


def test_the_javascript_reference_is_up_to_date():
    stored = json.loads(export.REFERENCE.read_text(encoding="utf-8"))
    fresh = json.loads(json.dumps(export.reference()))
    fits, fresh_fits = stored.pop("fits"), fresh.pop("fits")
    assert stored["step_limit"] == pytest.approx(fresh["step_limit"], rel=1e-9)
    # the last digits of a wave depend on the machine, the rest does not
    for name in ("eta_every_third_f4", "records_f4"):
        old, new = (
            np.frombuffer(base64.b64decode(side.pop(name)), "<f4")
            for side in (stored, fresh)
        )
        assert old.size > 400 and np.allclose(old, new, atol=1e-5), name
    stored.pop("step_limit"), fresh.pop("step_limit")
    assert stored == fresh
    assert fits.keys() == fresh_fits.keys()
    for name, fit in fits.items():
        assert fit.keys() == {"mean", "cov", "quantiles"}
        for part in fit:
            old, new = fit[part], fresh_fits[name][part]
            assert np.allclose(old, new, rtol=1e-6), (name, part)


def test_the_page_tells_the_same_story_as_python():
    """The quake and the places are written in both languages."""
    code = (ROOT / "web/js/story.js").read_text(encoding="utf-8")
    quake = re.search(r"const STORY = \{(.*?)\}", code)[1]
    fields = dict(part.split(":") for part in quake.replace(" ", "").split(","))
    assert {k: float(v) for k, v in fields.items()} == dataclasses.asdict(source.STORY)
    places = re.search(r"const BUOYS = \[(.*?)\];\nconst HAWAII = (.*?);", code, re.S)
    numbers = [float(n) for n in re.findall(r"[\d.]+", places[1] + places[2])]
    points = list(ocean.POINTS.values())[:4]
    assert numbers == [value for point in points for value in point]
