"""Links to the other projects and to the sources of section 9."""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
HTML = (ROOT / "web/index.html").read_text(encoding="utf-8")
LINKS = json.loads((ROOT / "web/links.json").read_text(encoding="utf-8"))
USED = sorted(set(re.findall(r'data-chapter="(\w+) ([\d.]+)"', HTML)))


def section(name):
    return re.search(rf'<section id="{name}".*?</section>', HTML, re.S)[0]


def test_every_chapter_is_known():
    assert {project for project, _ in USED} == set(LINKS)
    for project, chapter in USED:
        assert chapter in LINKS[project]["chapters"]


@pytest.mark.parametrize("project", LINKS)
def test_the_chapters_exist_in_the_project_next_door(project):
    folders = [
        path
        for path in ROOT.parent.glob(f"numerics-{project}*/notebooks")
        if path.is_dir()
    ]
    if not folders:
        pytest.skip(f"no checkout of {project} next to this one")
    for name, chapter in USED:
        if name == project:
            slug = LINKS[project]["chapters"][chapter]
            assert any(any(f.rglob(f"{slug}.*")) for f in folders), slug


def test_every_story_in_section_9_has_a_source():
    stories = re.findall(r"<article.*?</article>", section("why"), re.S)
    assert len(stories) == 4
    for story in stories:
        assert re.search(r'class="source" href="https://[^"]+">Source: ', story)


def test_section_8_has_no_controls():
    assert not re.search(r"<(button|input|select)\b", section("check"))


def test_three_doors():
    doors = re.findall(r"<article.*?</article>", section("doors"), re.S)
    # the name and the button both lead to the start page, not to a chapter
    projects = [re.findall(r'data-project="(\w+)"', door) for door in doors]
    assert projects == [[name, name] for name in LINKS]
    assert "data-chapter" not in section("doors")
