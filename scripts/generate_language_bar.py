#!/usr/bin/env python3
"""Regenerate assets/language-bar.svg from a user's public repositories.

Bytes per language are summed across all public, non-fork repositories via the
GitHub REST API, then rendered as a GitHub-style stacked bar plus legend.

Environment:
    GITHUB_USER   GitHub login to inspect (default: mzFaris)
    GITHUB_TOKEN  Token used for the API calls (recommended to avoid rate limits)
"""

import html
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from collections import Counter

API = "https://api.github.com"
USER = os.environ.get("GITHUB_USER", "mzFaris")
TOKEN = os.environ.get("GITHUB_TOKEN")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "language-bar.svg")

# GitHub Linguist colours (https://github.com/github/linguist/blob/master/lib/linguist/languages.yml)
COLORS = {
    "Assembly": "#6E4C13",
    "Astro": "#ff5a03",
    "C": "#555555",
    "C#": "#178600",
    "C++": "#f34b7d",
    "CSS": "#563d7c",
    "Clojure": "#db5855",
    "Dart": "#00B4AB",
    "Dockerfile": "#384d54",
    "Elixir": "#6e4a7e",
    "Erlang": "#B83998",
    "Go": "#00ADD8",
    "Groovy": "#4298b8",
    "HCL": "#844FBA",
    "HTML": "#e34c26",
    "Haskell": "#5e5086",
    "Java": "#b07219",
    "JavaScript": "#f1e05a",
    "Julia": "#a270ba",
    "Jupyter Notebook": "#DA5B0B",
    "Kotlin": "#A97BFF",
    "Less": "#1d365d",
    "Lua": "#000080",
    "Makefile": "#427819",
    "Nix": "#7e7eff",
    "Objective-C": "#438eff",
    "PHP": "#4F5D95",
    "PLpgSQL": "#336790",
    "Perl": "#0298c3",
    "PowerShell": "#012456",
    "Python": "#3572A5",
    "R": "#198CE7",
    "Ruby": "#701516",
    "Rust": "#dea584",
    "SCSS": "#c6538c",
    "Scala": "#c22d40",
    "Shell": "#89e051",
    "Solidity": "#AA6746",
    "Svelte": "#ff3e00",
    "Swift": "#F05138",
    "TeX": "#3D6117",
    "TypeScript": "#3178c6",
    "Typst": "#239dad",
    "Vim Script": "#199f4b",
    "Vue": "#41b883",
    "Zig": "#ec915c",
}
FALLBACK_COLOR = "#8b949e"

WIDTH, HEIGHT, RADIUS = 640, 10, 5
COLUMN_WIDTH, ROW_HEIGHT = 320, 22
FONT = "-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"


def get_json(url, attempts=4):
    """GET a JSON document, retrying on rate limits and transient failures."""
    for attempt in range(attempts):
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "language-bar-generator",
                "X-GitHub-Api-Version": "2022-11-28",
                **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}),
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:300]
            retryable = error.code in (403, 429) or error.code >= 500
            if retryable and attempt < attempts - 1:
                time.sleep(5 * (attempt + 1))
                continue
            raise SystemExit(f"GitHub API error {error.code} for {url}: {detail}")
        except urllib.error.URLError as error:
            if attempt < attempts - 1:
                time.sleep(5 * (attempt + 1))
                continue
            raise SystemExit(f"Could not reach {url}: {error.reason}")


def public_repos(user):
    """Yield all public repositories owned by the user."""
    page = 1
    while True:
        batch = get_json(f"{API}/users/{user}/repos?type=owner&per_page=100&page={page}")
        if not batch:
            return
        yield from batch
        if len(batch) < 100:
            return
        page += 1


def language_bytes(user):
    totals = Counter()
    for repo in public_repos(user):
        if repo.get("fork") or repo.get("disabled"):
            continue
        languages = get_json(repo["languages_url"])
        if not isinstance(languages, dict):
            raise SystemExit(f"Unexpected language payload for {repo['full_name']}")
        totals.update(languages)
    return totals


def render(totals):
    total = sum(totals.values())
    if not total:
        raise SystemExit("No language data found for the given user")

    items = [(name, count, count / total * 100) for name, count in totals.most_common()]
    rows = max(1, math.ceil(len(items) / 2))
    height = 30 + (rows - 1) * ROW_HEIGHT + 10

    segments = []
    x = 0.0
    for name, count, _ in items:
        width = WIDTH * count / total
        segments.append(
            f'<rect x="{x:.2f}" y="0" width="{width:.2f}" height="{HEIGHT}" '
            f'fill="{COLORS.get(name, FALLBACK_COLOR)}"/>'
        )
        x += width

    legend = []
    for index, (name, _, percent) in enumerate(items):
        column, row = divmod(index, rows)
        cx, cy = column * COLUMN_WIDTH, 30 + row * ROW_HEIGHT
        legend.append(
            f'<circle cx="{cx + 4}" cy="{cy}" r="4" fill="{COLORS.get(name, FALLBACK_COLOR)}"/>'
            f'<text x="{cx + 14}" y="{cy + 4}" font-family="{FONT}" font-size="12" fill="#6e7781">'
            f'{html.escape(name)}<tspan dx="4" fill="#8b949e">{percent:.1f}%</tspan></text>'
        )

    label = html.escape(
        "Language breakdown: "
        + ", ".join(f"{name} {percent:.1f}%" for name, _, percent in items)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" role="img" aria-label="{label}">\n'
        f'  <defs><clipPath id="bar"><rect width="{WIDTH}" height="{HEIGHT}" rx="{RADIUS}"/></clipPath></defs>\n'
        "  <g clip-path=\"url(#bar)\">\n    "
        + "\n    ".join(segments)
        + "\n  </g>\n  "
        + "\n  ".join(legend)
        + "\n</svg>\n"
    )


def main():
    svg = render(language_bytes(USER))
    with open(OUT, "w", encoding="utf-8") as handle:
        handle.write(svg)
    print(f"Wrote {os.path.relpath(OUT, ROOT)} ({len(svg)} bytes)")


if __name__ == "__main__":
    sys.exit(main())
