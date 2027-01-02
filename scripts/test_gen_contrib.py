import datetime as dt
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
