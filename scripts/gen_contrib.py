#!/usr/bin/env python3
"""Generate minimalist dark/light GitHub contribution graph SVGs."""

from __future__ import annotations

import datetime as dt
import json
import os
import urllib.request
import xml.etree.ElementTree as ET

USERNAME = os.environ.get("GITHUB_REPOSITORY_OWNER", "AkashPriyadarshii")
TOKEN = os.environ.get("CONTRIB_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""

LEVEL_MAP = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}

THEMES = {
    "light": {
        "levels": ["#ebedf0", "#cfd5dc", "#9ba5b1", "#57606a", "#1f2328"],
        "text": "#656d76",
        "stroke": "#1f2328",
        "stroke_opacity": "0.06",
    },
    "dark": {
        "levels": ["#161b22", "#262c36", "#485260", "#8b949e", "#e6edf3"],
        "text": "#8b949e",
        "stroke": "#f0f6fc",
        "stroke_opacity": "0.08",
    },
}

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""


def fetch_calendar() -> dict:
    now = dt.datetime.now(dt.timezone.utc)
    start = now - dt.timedelta(days=365)
    payload = json.dumps(
        {
            "query": QUERY,
            "variables": {
                "login": USERNAME,
                "from": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "to": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "gen-contrib-svg",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def compute_metrics(weeks: list[dict]) -> tuple[int, int, int, int, str]:
    days = sorted(
        (d for w in weeks for d in w["contributionDays"]),
        key=lambda d: d["date"],
    )
    active_days = sum(1 for d in days if d["contributionCount"] > 0)
    longest = 0
    run = 0
    peak_count = 0
    peak_date = ""
    for d in days:
        c = d["contributionCount"]
        if c > peak_count:
            peak_count = c
            peak_day = dt.date.fromisoformat(d["date"])
            peak_date = f"{peak_day:%b} {peak_day.day}"
        if c > 0:
            run += 1
            if run > longest:
                longest = run
        else:
            run = 0

    current = 0
    for i in range(len(days) - 1, -1, -1):
        if days[i]["contributionCount"] > 0:
            current += 1
        elif i == len(days) - 1:
            continue
        else:
            break
    return active_days, current, longest, peak_count, peak_date


def render_svg(calendar: dict, theme_name: str) -> str:
    theme = THEMES[theme_name]
    weeks = calendar["weeks"]
    total = sum(
        d["contributionCount"] for w in weeks for d in w["contributionDays"]
    )
    active_days, current_streak, longest_streak, peak_count, peak_date = compute_metrics(weeks)

    cell = 11
    gap = 3
    pitch = cell + gap
    left_pad = 30
    top_pad = 20
    width = left_pad + len(weeks) * pitch + 4
    height = top_pad + 7 * pitch + 24

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{USERNAME} GitHub contribution graph">',
        '<style>text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;}</style>',
    ]

    # Month labels
    last_month = None
    for col, w in enumerate(weeks):
        if not w["contributionDays"]:
            continue
        first_date = dt.date.fromisoformat(w["contributionDays"][0]["date"])
        if first_date.month != last_month and (col == 0 or first_date.day <= 7):
            x = left_pad + col * pitch
            parts.append(
                f'<text x="{x}" y="12" font-size="10" fill="{theme["text"]}">{first_date.strftime("%b")}</text>'
            )
            last_month = first_date.month

    # Weekday labels
    for row, label in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        y = top_pad + row * pitch + 9
        parts.append(
            f'<text x="0" y="{y}" font-size="10" fill="{theme["text"]}">{label}</text>'
        )

    # Cells
    for col, w in enumerate(weeks):
        for d in w["contributionDays"]:
            date_obj = dt.date.fromisoformat(d["date"])
            row = (date_obj.weekday() + 1) % 7  # Sun=0 .. Sat=6
            x = left_pad + col * pitch
            y = top_pad + row * pitch
            lvl = LEVEL_MAP.get(d["contributionLevel"], 0)
            fill = theme["levels"][lvl]
            count = d["contributionCount"]
            parts.append(
                f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" fill="{fill}" stroke="{theme["stroke"]}" stroke-width="1" stroke-opacity="{theme["stroke_opacity"]}"><title>{count} contributions on {d["date"]}</title></rect>'
            )

    # Footer summary + legend
    footer_y = top_pad + 7 * pitch + 16
    summary = f"{total:,} contributions · {active_days} active days · {current_streak}d streak (best: {longest_streak}d) · Peak: {peak_count} ({peak_date})"
    parts.append(
        f'<text x="{left_pad}" y="{footer_y}" font-size="11" fill="{theme["text"]}">{summary}</text>'
    )

    legend_x = width - 108
    parts.append(
        f'<text x="{legend_x - 28}" y="{footer_y}" font-size="10" fill="{theme["text"]}">Less</text>'
    )
    for i, color in enumerate(theme["levels"]):
        lx = legend_x + i * 14
        parts.append(
            f'<rect x="{lx}" y="{footer_y - 9}" width="10" height="10" rx="2" fill="{color}" stroke="{theme["stroke"]}" stroke-width="1" stroke-opacity="{theme["stroke_opacity"]}"/>'
        )
    parts.append(
        f'<text x="{legend_x + 74}" y="{footer_y}" font-size="10" fill="{theme["text"]}">More</text>'
    )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def validate_svg(svg: str, expected_days: int) -> None:
    root = ET.fromstring(svg)
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError(f"unexpected SVG root element: {root.tag}")
    day_cells = sum(1 for _ in root.iter("{http://www.w3.org/2000/svg}title"))
    if day_cells != expected_days:
        raise ValueError(f"SVG rendered {day_cells} day cells, expected {expected_days}")


def main() -> None:
    if not TOKEN:
        raise SystemExit("GITHUB_TOKEN or CONTRIB_TOKEN is required")
    cal = fetch_calendar()
    expected_days = sum(len(w["contributionDays"]) for w in cal["weeks"])
    if expected_days == 0:
        raise SystemExit("contribution calendar is empty")
    rendered = {}
    for theme in ("light", "dark"):
        svg = render_svg(cal, theme)
        validate_svg(svg, expected_days)
        rendered[theme] = svg
    os.makedirs("assets", exist_ok=True)
    for theme, svg in rendered.items():
        with open(f"assets/contrib-{theme}.svg", "w", encoding="utf-8", newline="\n") as f:
            f.write(svg)


if __name__ == "__main__":
    main()
