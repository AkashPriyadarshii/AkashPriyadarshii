#!/usr/bin/env python3
"""Generate minimalist dark/light GitHub contribution graph SVGs."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET

USERNAME = os.environ.get("GITHUB_REPOSITORY_OWNER", "AkashPriyadarshii")
TOKEN = os.environ.get("GITHUB_TOKEN", "")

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


def calendar_range(year: int, now: dt.datetime | None = None) -> tuple[str, str]:
    now = now or dt.datetime.now(dt.timezone.utc)
    start = dt.datetime(year, 1, 1, tzinfo=dt.timezone.utc)
    if year == now.year:
        end = now
    else:
        end = dt.datetime(year, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc)
    return (
        start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        end.strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


def fetch_calendar(year: int | None = None) -> dict:
    now = dt.datetime.now(dt.timezone.utc)
    year = year or now.year
    start_iso, end_iso = calendar_range(year, now)
    payload = json.dumps(
        {
            "query": QUERY,
            "variables": {
                "login": USERNAME,
                "from": start_iso,
                "to": end_iso,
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


def year_grid(year: int) -> tuple[dt.date, int]:
    """Return the Sunday starting the calendar grid and its week-column count."""
    jan1 = dt.date(year, 1, 1)
    grid_start = jan1 - dt.timedelta(days=(jan1.weekday() + 1) % 7)
    dec31 = dt.date(year, 12, 31)
    weeks = ((dec31 - grid_start).days // 7) + 1
    return grid_start, weeks


def render_svg(calendar: dict, theme_name: str) -> str:
    theme = THEMES[theme_name]
    weeks = calendar["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    if not days:
        raise ValueError("calendar has no contribution days")
    first_day = dt.date.fromisoformat(min(d["date"] for d in days))
    year_days = [d for d in days if int(d["date"][:4]) == first_day.year]
    total = sum(d["contributionCount"] for d in year_days)
    active_days, current_streak, longest_streak, peak_count, peak_date = compute_metrics(weeks)

    last_day = dt.date.fromisoformat(max(d["date"] for d in days))
    year = first_day.year
    grid_start, week_columns = year_grid(year)

    cell = 11
    gap = 3
    pitch = cell + gap
    left_pad = 30
    top_pad = 20
    width = left_pad + week_columns * pitch + 4
    height = top_pad + 7 * pitch + 24

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{USERNAME} GitHub contribution graph">',
        '<style>text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;}</style>',
    ]

    # Month labels
    last_month = None
    for col in range(week_columns):
        first_date = max(grid_start + dt.timedelta(days=col * 7), dt.date(year, 1, 1))
        if first_date > last_day or first_date.year != year:
            break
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

    # Cells (grid spans the whole calendar year; future days are not drawn)
    for d in days:
        date_obj = dt.date.fromisoformat(d["date"])
        if date_obj.year != year:
            continue
        col = (date_obj - grid_start).days // 7
        if col < 0 or col >= week_columns:
            continue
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


DAY_TITLE_RE = re.compile(r"^(\d+) contributions on (\d{4}-\d{2}-\d{2})$")
SVG_NS = "{http://www.w3.org/2000/svg}"


def svg_year(svg: str) -> int | None:
    years = [
        int(match.group(2)[:4])
        for match in (
            DAY_TITLE_RE.match((title.text or "").strip())
            for title in ET.fromstring(svg).iter(f"{SVG_NS}title")
        )
        if match
    ]
    return max(years) if years else None


def archive_stale_assets(
    assets_dir: str = "assets", current_year: int | None = None
) -> list[str]:
    current_year = current_year or dt.datetime.now(dt.timezone.utc).year
    archive_dir = os.path.join(assets_dir, "archive")
    archived = []
    for theme in ("light", "dark"):
        path = os.path.join(assets_dir, f"contrib-{theme}.svg")
        if not os.path.exists(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                year = svg_year(f.read())
        except (OSError, ET.ParseError, ValueError):
            continue
        if year is None or year >= current_year:
            continue
        dest = os.path.join(archive_dir, f"contrib-{year}-{theme}.svg")
        if os.path.exists(dest):
            continue
        os.makedirs(archive_dir, exist_ok=True)
        with open(path, encoding="utf-8") as src, open(
            dest, "w", encoding="utf-8", newline="\n"
        ) as dst:
            dst.write(src.read())
        archived.append(dest)
    return archived


def archive_year(year: int, assets_dir: str = "assets") -> list[str]:
    if year >= dt.datetime.now(dt.timezone.utc).year:
        raise SystemExit("--archive-year only accepts a completed year")
    cal = fetch_calendar(year)
    expected_days = sum(len(w["contributionDays"]) for w in cal["weeks"])
    if expected_days == 0:
        raise SystemExit("contribution calendar is empty")
    archive_dir = os.path.join(assets_dir, "archive")
    os.makedirs(archive_dir, exist_ok=True)
    written = []
    for theme in ("light", "dark"):
        svg = render_svg(cal, theme)
        validate_svg(svg, expected_days)
        path = os.path.join(archive_dir, f"contrib-{year}-{theme}.svg")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(svg)
        written.append(path)
    return written


def check_committed_svgs(
    assets_dir: str = "assets", expected_year: int | None = None
) -> list[str]:
    problems: list[str] = []
    data: dict[str, dict[str, int]] = {}
    for theme in ("light", "dark"):
        path = os.path.join(assets_dir, f"contrib-{theme}.svg")
        try:
            with open(path, encoding="utf-8") as f:
                root = ET.fromstring(f.read())
        except (OSError, ET.ParseError) as exc:
            problems.append(f"{path}: {exc}")
            continue
        cells: dict[str, int] = {}
        for title in root.iter(f"{SVG_NS}title"):
            match = DAY_TITLE_RE.match((title.text or "").strip())
            if not match:
                problems.append(f"{path}: unexpected cell title {title.text!r}")
                continue
            count, date = int(match.group(1)), match.group(2)
            if date in cells:
                problems.append(f"{path}: duplicate day {date}")
            cells[date] = count
        if not cells:
            problems.append(f"{path}: no day cells")
        footer = next(
            (
                el.text or ""
                for el in root.iter(f"{SVG_NS}text")
                if " contributions" in (el.text or "")
            ),
            "",
        )
        total_match = re.search(r"([\d,]+) contributions", footer)
        expected_total = (
            int(total_match.group(1).replace(",", "")) if total_match else -1
        )
        if expected_total != sum(cells.values()):
            problems.append(
                f"{path}: footer total "
                f"{total_match.group(1) if total_match else 'missing'} "
                f"!= cell sum {sum(cells.values())}"
            )
        if expected_year is not None and cells:
            latest = max(cells)[:4]
            if int(latest) != expected_year:
                problems.append(
                    f"{path}: latest day is in {latest}, expected {expected_year}"
                )
        data[theme] = cells
    if len(data) == 2 and data["light"] != data["dark"]:
        problems.append("light and dark SVGs contain different day data")
    return problems


def main() -> None:
    if not TOKEN:
        raise SystemExit("GITHUB_TOKEN is required")
    cal = fetch_calendar()
    expected_days = sum(len(w["contributionDays"]) for w in cal["weeks"])
    if expected_days == 0:
        raise SystemExit("contribution calendar is empty")
    rendered = {}
    for theme in ("light", "dark"):
        svg = render_svg(cal, theme)
        validate_svg(svg, expected_days)
        rendered[theme] = svg
    for path in archive_stale_assets():
        print(f"archived {path}")
    os.makedirs("assets", exist_ok=True)
    for theme, svg in rendered.items():
        with open(f"assets/contrib-{theme}.svg", "w", encoding="utf-8", newline="\n") as f:
            f.write(svg)


def cli(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="validate committed SVGs without fetching data",
    )
    parser.add_argument(
        "--archive-year",
        type=int,
        help="render a completed calendar year into assets/archive/",
    )
    args = parser.parse_args(argv)
    if args.check:
        problems = check_committed_svgs(
            expected_year=dt.datetime.now(dt.timezone.utc).year
        )
        if problems:
            raise SystemExit("\n".join(problems))
        print("committed SVGs ok")
    elif args.archive_year:
        for path in archive_year(args.archive_year):
            print(f"wrote {path}")
    else:
        main()


if __name__ == "__main__":
    cli()
