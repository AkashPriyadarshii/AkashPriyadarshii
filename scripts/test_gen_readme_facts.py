import os
import tempfile
import unittest
from unittest import mock

import gen_readme_facts as grf

SAMPLE_README = """# Title

editorial intro

<!-- AUTO:OPEN-SOURCE:START -->
* old
<!-- AUTO:OPEN-SOURCE:END -->

## Writing

<!-- AUTO:WRITING:START -->
* old post
<!-- AUTO:WRITING:END -->

version (<!-- AUTO:KHARCHA_VERSION:START -->`v0.0.1`<!-- AUTO:KHARCHA_VERSION:END -->)

editorial footer
"""

RSS_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Blog</title>
<item><title>Newest</title><link>https://example.test/new/</link><pubDate>Sat, 07 Nov 2026 00:00:00 GMT</pubDate></item>
<item><title>Older</title><link>https://example.test/old/</link><pubDate>Fri, 18 Sep 2026 00:00:00 GMT</pubDate></item>
<item><title>Tie A</title><link>https://example.test/tie-a/</link><pubDate>Thu, 17 Sep 2026 00:00:00 GMT</pubDate></item>
<item><title>Tie B</title><link>https://example.test/tie-b/</link><pubDate>Thu, 17 Sep 2026 00:00:00 GMT</pubDate></item>
</channel></rss>
"""


def item(number, repo, merged, login="AkashPriyadarshii"):
    return {
        "number": number,
        "title": f"PR {number} [x]",
        "html_url": f"https://github.com/{repo}/pull/{number}",
        "repository_url": f"https://api.github.com/repos/{repo}",
        "closed_at": merged,
        "user": {"login": login},
        "pull_request": {},
    }


class RenderTests(unittest.TestCase):
    def test_select_filters_and_sorts(self):
        payload = {
            "items": [
                item(1, "a/one", "2026-01-01T00:00:00Z"),
                item(2, "b/two", "2026-03-01T00:00:00Z"),
                item(3, "c/three", "2026-02-01T00:00:00Z", login="someoneelse"),
                {"number": 4, "repository_url": "x/y", "closed_at": None},
            ]
        }
        prs = grf.select_open_source_prs(
            payload, "AkashPriyadarshii", 2, allowlist={"b/two#2", "a/one#1"}
        )
        self.assertEqual([p["number"] for p in prs], [2, 1])
        self.assertEqual(prs[0]["repo"], "b/two")

    def test_select_respects_allowlist(self):
        payload = {
            "items": [
                item(1, "a/one", "2026-01-01T00:00:00Z"),
                item(2, "b/two", "2026-03-01T00:00:00Z"),
            ]
        }
        prs = grf.select_open_source_prs(
            payload, "AkashPriyadarshii", 5, allowlist={"a/one#1"}
        )
        self.assertEqual([p["number"] for p in prs], [1])

    def test_default_allowlist_keeps_only_curated_prs(self):
        payload = {
            "items": [
                item(5084, "atuinsh/atuin", "2026-12-29T10:00:00Z"),
                item(15, "aoprisan/ccsync", "2026-12-28T10:00:00Z"),
                item(1, "priyaranjan122002/kharcha-lens", "2026-12-07T10:00:00Z"),
                item(90, "neiii/awesome-blood", "2026-12-27T10:00:00Z"),
            ]
        }
        prs = grf.select_open_source_prs(payload, "AkashPriyadarshii", 6)
        self.assertEqual(
            [f"{p['repo']}#{p['number']}" for p in prs],
            [
                "atuinsh/atuin#5084",
                "priyaranjan122002/kharcha-lens#1",
            ],
        )

    def test_render_open_source_formats_lines(self):
        prs = grf.select_open_source_prs(
            {"items": [item(7, "a/one", "2026-12-28T17:33:38Z")]},
            "AkashPriyadarshii",
            5,
            allowlist=None,
        )
        text = grf.render_open_source(prs)
        self.assertEqual(
            text,
            "* [**a/one#7**](https://github.com/a/one/pull/7) "
            "(merged Dec 2026) — PR 7 \\[x\\]",
        )

    def test_parse_rss_sorts_by_date_keeps_tie_order_and_limits(self):
        posts = grf.parse_rss(RSS_XML, 3)
        self.assertEqual([p["title"] for p in posts], ["Newest", "Older", "Tie A"])
        self.assertEqual(posts[0]["url"], "https://example.test/new/")

    def test_replace_marker_block_preserves_outside_text(self):
        updated = grf.replace_marker(SAMPLE_README, "OPEN-SOURCE", "* new one")
        self.assertIn(
            "<!-- AUTO:OPEN-SOURCE:START -->\n* new one\n<!-- AUTO:OPEN-SOURCE:END -->",
            updated,
        )
        self.assertIn("editorial intro", updated)
        self.assertIn("* old post", updated)

    def test_replace_marker_inline(self):
        updated = grf.replace_marker(
            SAMPLE_README, "KHARCHA_VERSION", "`v9.9.9`", inline=True
        )
        self.assertIn(
            "(<!-- AUTO:KHARCHA_VERSION:START -->`v9.9.9`<!-- AUTO:KHARCHA_VERSION:END -->)",
            updated,
        )

    def test_replace_marker_requires_exactly_one_pair(self):
        with self.assertRaises(ValueError):
            grf.replace_marker(SAMPLE_README, "MISSING", "x")
        broken = SAMPLE_README.replace(
            "<!-- AUTO:WRITING:END -->", "<!-- AUTO:WRITING:END -->\n<!-- AUTO:WRITING:END -->"
        )
        with self.assertRaises(ValueError):
            grf.replace_marker(broken, "WRITING", "x")


class BuildReadmeTests(unittest.TestCase):
    def fake_fetchers(self):
        return (
            mock.patch.object(
                grf,
                "fetch_search_prs",
                return_value=[
                    {
                        "repo": "a/one",
                        "number": 7,
                        "title": "PR 7",
                        "url": "https://github.com/a/one/pull/7",
                        "merged": "2026-12-28T17:33:38Z",
                    }
                ],
            ),
            mock.patch.object(
                grf,
                "fetch_rss",
                return_value=[
                    {"title": "Newest", "url": "https://example.test/new/"},
                ],
            ),
            mock.patch.object(grf, "fetch_latest_release", return_value="v9.9.9"),
        )

    def test_build_readme_updates_all_markers_only(self):
        p1, p2, p3 = self.fake_fetchers()
        with p1, p2, p3:
            updated = grf.build_readme(SAMPLE_README, "")
        self.assertIn("a/one#7", updated)
        self.assertIn("https://example.test/new/", updated)
        self.assertIn("<!-- AUTO:KHARCHA_VERSION:START -->`v9.9.9`<!-- AUTO:KHARCHA_VERSION:END -->", updated)
        self.assertNotIn("* old", updated)
        self.assertTrue(updated.startswith("# Title\n\neditorial intro"))
        self.assertTrue(updated.endswith("editorial footer\n"))

    def test_main_check_and_write(self):
        p1, p2, p3 = self.fake_fetchers()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "README.md")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(SAMPLE_README)
            with p1, p2, p3:
                self.assertEqual(grf.main(["--check", "--readme", path]), 1)
                self.assertEqual(grf.main(["--readme", path]), 0)
                self.assertEqual(grf.main(["--check", "--readme", path]), 0)
                with open(path, encoding="utf-8") as f:
                    self.assertIn("a/one#7", f.read())
