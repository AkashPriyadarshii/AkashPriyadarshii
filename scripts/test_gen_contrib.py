import datetime as dt
import os
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET

import gen_contrib

NS = "{http://www.w3.org/2000/svg}"


def make_calendar(week_count: int) -> dict:
    start = dt.date(2026, 1, 4)  # Sunday
    weeks = []
    index = 0
    for _ in range(week_count):
        days = []
        for _ in range(7):
            count = index % 3
            days.append(
                {
                    "date": (start + dt.timedelta(days=index)).isoformat(),
                    "contributionCount": count,
                    "contributionLevel": "FIRST_QUARTILE" if count else "NONE",
                }
            )
            index += 1
        weeks.append({"contributionDays": days})
    return {"totalContributions": 0, "weeks": weeks}


def footer_text(svg: str) -> str:
    root = ET.fromstring(svg)
    return next(
        el.text
        for el in root.iter(f"{NS}text")
        if el.text and "contributions ·" in el.text
    )


class RenderSvgTests(unittest.TestCase):
    def test_renders_all_weeks_and_sums_their_counts(self):
        calendar = make_calendar(54)
        svg = gen_contrib.render_svg(calendar, "light")
        root = ET.fromstring(svg)
        self.assertEqual(len(list(root.iter(f"{NS}title"))), 54 * 7)
        expected = sum(
            d["contributionCount"]
            for w in calendar["weeks"]
            for d in w["contributionDays"]
        )
        self.assertIn(f"{expected:,} contributions", footer_text(svg))

    def test_peak_date_is_platform_independent(self):
        calendar = make_calendar(1)
        calendar["weeks"][0]["contributionDays"][1]["contributionCount"] = 7
        footer = footer_text(gen_contrib.render_svg(calendar, "dark"))
        self.assertIn("Peak: 7 (Jan 5)", footer)

    def test_validate_svg_rejects_missing_day_cells(self):
        svg = gen_contrib.render_svg(make_calendar(1), "light")
        with self.assertRaises(ValueError):
            gen_contrib.validate_svg(svg, 8)
        gen_contrib.validate_svg(svg, 7)


class CalendarRangeTests(unittest.TestCase):
    def test_current_year_runs_from_jan_1_to_now(self):
        now = dt.datetime(2027, 1, 2, 6, 30, tzinfo=dt.timezone.utc)
        self.assertEqual(
            gen_contrib.calendar_range(2027, now),
            ("2027-01-01T00:00:00Z", "2027-01-02T06:30:00Z"),
        )

    def test_completed_year_runs_to_dec_31(self):
        now = dt.datetime(2027, 1, 2, 6, 30, tzinfo=dt.timezone.utc)
        self.assertEqual(
            gen_contrib.calendar_range(2026, now),
            ("2026-01-01T00:00:00Z", "2026-12-31T23:59:59Z"),
        )

    def test_svg_year_reads_latest_day_title(self):
        svg = gen_contrib.render_svg(make_calendar(1), "light")
        self.assertEqual(gen_contrib.svg_year(svg), 2026)


class ComputeMetricsTests(unittest.TestCase):
    def test_current_streak_ignores_today_zero(self):
        start = dt.date(2026, 1, 4)
        days = [
            {
                "date": (start + dt.timedelta(days=i)).isoformat(),
                "contributionCount": count,
            }
            for i, count in enumerate([1, 0, 1, 1, 0])
        ]
        active, current, longest, peak, _ = gen_contrib.compute_metrics(
            [{"contributionDays": days}]
        )
        self.assertEqual((active, current, longest, peak), (3, 2, 2, 1))


class CheckCommittedSvgsTests(unittest.TestCase):
    def write_svgs(self, directory: str) -> None:
        calendar = make_calendar(53)
        for theme in ("light", "dark"):
            with open(
                os.path.join(directory, f"contrib-{theme}.svg"),
                "w",
                encoding="utf-8",
                newline="\n",
            ) as f:
                f.write(gen_contrib.render_svg(calendar, theme))

    def test_matching_svgs_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write_svgs(tmp)
            self.assertEqual(gen_contrib.check_committed_svgs(tmp), [])

    def test_light_dark_mismatch_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write_svgs(tmp)
            path = os.path.join(tmp, "contrib-dark.svg")
            with open(path, encoding="utf-8") as f:
                svg = f.read()
            svg = svg.replace("1 contributions on ", "2 contributions on ", 1)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(svg)
            problems = gen_contrib.check_committed_svgs(tmp)
            self.assertTrue(any("different day data" in p for p in problems))

    def test_expected_year_mismatch_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write_svgs(tmp)
            problems = gen_contrib.check_committed_svgs(tmp, expected_year=2026)
            self.assertTrue(any("expected 2026" in p for p in problems))

    def test_archive_stale_assets_copies_previous_year(self):
        with tempfile.TemporaryDirectory() as tmp:
            calendar = make_calendar(1)  # 2026-01-04 .. 2026-01-10
            for theme in ("light", "dark"):
                with open(
                    os.path.join(tmp, f"contrib-{theme}.svg"),
                    "w",
                    encoding="utf-8",
                    newline="\n",
                ) as f:
                    f.write(gen_contrib.render_svg(calendar, theme))
            self.assertEqual(gen_contrib.archive_stale_assets(tmp, 2026), [])
            archived = gen_contrib.archive_stale_assets(tmp, 2027)
            self.assertEqual(
                sorted(os.path.basename(p) for p in archived),
                ["contrib-2026-dark.svg", "contrib-2026-light.svg"],
            )
            # Second run does not overwrite an existing archive snapshot.
            self.assertEqual(gen_contrib.archive_stale_assets(tmp, 2027), [])

    def test_footer_total_mismatch_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write_svgs(tmp)
            path = os.path.join(tmp, "contrib-light.svg")
            with open(path, encoding="utf-8") as f:
                svg = f.read()
            svg = re.sub(r">[\d,]+ contributions ·", ">9,999 contributions ·", svg, count=1)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(svg)
            problems = gen_contrib.check_committed_svgs(tmp)
            self.assertTrue(any("footer total" in p for p in problems))
