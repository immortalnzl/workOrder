import argparse
import sys
import unittest

from browser_automation.map_page import build_command
from browser_automation.scrape import parse_fill_action, validate_url


class ScrapeArgumentTests(unittest.TestCase):
    def test_accepts_http_and_https_urls(self):
        self.assertEqual(validate_url("https://example.com/path"), "https://example.com/path")
        self.assertEqual(validate_url("http://localhost:8000"), "http://localhost:8000")

    def test_rejects_non_http_urls(self):
        for value in ("example.com", "file:///tmp/page.html", "ftp://example.com"):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                validate_url(value)

    def test_fill_splits_only_on_first_equals(self):
        self.assertEqual(parse_fill_action("#query=a=b"), ("#query", "a=b"))

    def test_fill_requires_selector_and_equals(self):
        for value in ("query", "=text", "  =text"):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                parse_fill_action(value)

    def test_codegen_command_uses_python_and_chromium(self):
        url = "https://example.com"
        self.assertEqual(
            build_command(url),
            [
                sys.executable,
                "-m",
                "playwright",
                "codegen",
                "--target=python",
                "--browser=chromium",
                url,
            ],
        )


if __name__ == "__main__":
    unittest.main()
