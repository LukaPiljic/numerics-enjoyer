"""Build the finished page: web/ plus data and facts -> site/.

    uv run python scripts/build_site.py
    python3 -m http.server -d site 8000        # http://localhost:8000

<span data-fact="name"></span> gets the text of the fact, and
<a data-chapter="simulator 2.3">text</a> the address from web/links.json, or
"(coming soon)" while that project is not public. <a data-project="simulator">
leads to the front page of a project.

Every style, script and data file is asked for with ?v= and the version of the
site. Browsers keep files for a while without asking whether they are current;
after a change the new page would get old styles and old scripts.
"""

import base64
import hashlib
import json
import re
import shutil
from pathlib import Path

from enjoyer import export

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
FACT = re.compile(r'(<(\w+)[^>]*\bdata-fact="([^"]+)"[^>]*>)\s*(</\2>)')
PROJECT = re.compile(r'<a([^>]*?) data-project="(\w+)"([^>]*)>(.*?)</a>', re.S)
CHAPTER = re.compile(r'<a([^>]*?) data-chapter="(\w+) ([\d.]+)"([^>]*)>(.*?)</a>', re.S)


def fill_facts(html: str, facts: dict[str, dict]) -> str:
    """Put the text of every fact into its element. KeyError if one is unknown."""
    return FACT.sub(lambda m: m[1] + facts[m[3]]["text"] + m[4], html)


def fill_links(html: str, links: dict[str, dict]) -> str:
    """Give every chapter link its address. KeyError if a chapter is unknown."""

    def link(match: re.Match) -> str:
        before, project, number, after, text = match.groups()
        entry = links[project]
        slug = entry["chapters"][number]
        if not entry["live"]:
            return f'<span class="ref wide soon">{text} (coming soon)</span>'
        return f'<a{before} href="{entry["url"]}{slug}/"{after}>{text}</a>'

    def home(match: re.Match) -> str:
        before, project, after, text = match.groups()
        if not links[project]["live"]:
            if "btn" in before:
                return '<span class="ref wide soon">Coming soon</span>'
            return f"<span{before}{after}>{text}</span>"
        return f'<a{before} href="{links[project]["url"]}"{after}>{text}</a>'

    return CHAPTER.sub(link, PROJECT.sub(home, html))


OWN_FILE = re.compile(
    r"""((?:href|src)="(?:js/)?[\w-]+\.(?:css|js|webp)|"""  # in the page
    r"""from "\./[\w-]+\.js|new URL\("[\w-]+\.js|"""  # in a module
    r"""`\.\./data/\$\{name\})(?=["`])"""
)


# Only this site's own files, and the two short scripts in the page itself. What
# else ends up in the page, by mistake or by attack, does not run.
POLICY = (
    "default-src 'none'; script-src 'self' {scripts}; style-src 'self'; "
    "img-src 'self'; font-src 'self'; connect-src 'self'; worker-src 'self'; "
    "base-uri 'none'; form-action 'none'"
)


def add_policy(html: str) -> str:
    """Put the Content-Security-Policy with the hashes of the scripts in <head>."""
    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    hashes = (hashlib.sha256(script.encode()).digest() for script in scripts)
    allowed = " ".join(f"'sha256-{base64.b64encode(h).decode()}'" for h in hashes)
    policy = POLICY.format(scripts=allowed)
    first = '<meta charset="utf-8">'
    if html.count(first) != 1:
        raise ValueError("no place for the Content-Security-Policy")
    return html.replace(
        first,
        f'{first}\n<meta http-equiv="Content-Security-Policy" content="{policy}">',
    )


def add_versions(site: Path) -> str:
    """Put the version of the site behind the address of its files."""
    digest = hashlib.sha256()
    for file in sorted(p for p in site.rglob("*") if p.is_file()):
        digest.update(file.read_bytes())
    version = digest.hexdigest()[:10]
    for file in [site / "index.html", *site.glob("js/*.js")]:
        text = file.read_text(encoding="utf-8")
        file.write_text(OWN_FILE.sub(rf"\1?v={version}", text), encoding="utf-8")
    return version


def build(site: Path = ROOT / "site") -> Path:
    """Write the site into an empty folder and return it."""
    if site.exists():
        shutil.rmtree(site)
    shutil.copytree(WEB, site, ignore=shutil.ignore_patterns("data", "links.json"))
    export.write(site / "data")
    links = json.loads((WEB / "links.json").read_text(encoding="utf-8"))
    page = site / "index.html"
    html = page.read_text(encoding="utf-8")
    html = fill_links(fill_facts(html, export.facts()), links)
    page.write_text(add_policy(html), encoding="utf-8")
    add_versions(site)
    return site


if __name__ == "__main__":
    site = build()
    size = sum(p.stat().st_size for p in site.rglob("*") if p.is_file())
    print(f"{site}: {size / 1e3:.0f} kB")
