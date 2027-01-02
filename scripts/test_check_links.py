import unittest

import check_links


class ExtractUrlsTests(unittest.TestCase):
    def test_filters_badges_dedupes_and_strips_trailing_punctuation(self):
        markdown = (
            "![Stars](https://img.shields.io/github/stars/x/y?style=social) "
            "![Views](https://komarev.com/ghpvc/?username=x) "
            "[site](https://example.test/page/). "
            "again https://example.test/page/ and https://github.com/a/b"
        )
        self.assertEqual(
            check_links.extract_urls(markdown),
            ["https://example.test/page/", "https://github.com/a/b"],
        )


class FailureClassificationTests(unittest.TestCase):
    def test_2xx_3xx_pass(self):
        self.assertFalse(check_links.is_failure("https://github.com/a/b", 200))
        self.assertFalse(check_links.is_failure("https://github.com/a/b", 301))

    def test_non_allowed_host_failure(self):
        self.assertTrue(check_links.is_failure("https://github.com/a/b", 404))
        self.assertTrue(check_links.is_failure("https://example.test/", "URLError"))

    def test_bot_blocked_host_allowed_but_ok_status_passes(self):
        self.assertFalse(check_links.is_failure("https://buymeacoffee.com/x", 403))
        self.assertFalse(check_links.is_failure("https://www.linkedin.com/in/x", 999))
        self.assertFalse(check_links.is_failure("https://x.com/x", 200))
