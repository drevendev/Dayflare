"""No-network reader checks for the pinned D02 diagnostic."""
import os
from pathlib import Path
import subprocess
import sys
import unittest
from html.parser import HTMLParser

from tools.m1_baseline_reader import number, render
from tools.m1_baseline_sensitivity import report


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs)["href"])


class BaselineReaderTests(unittest.TestCase):
    def test_exact_retained_panels_and_links(self):
        for panel, expected in (("10", 0), ("19", 4)):
            data = report(panel)
            html = render(panel, data)
            self.assertEqual(html, render(panel, data))
            self.assertEqual(html.count('<li class="card'), int(panel))
            self.assertEqual(html.count('<li class="card sensitive">'), expected)
            self.assertIn(f"{expected} / {panel} direction-sensitive", html)
            self.assertIn(data["source_csv_sha256"], html)
            self.assertNotIn("<script", html)
            links = Links()
            links.feed(html)
            self.assertEqual(len(set(links.links)), int(panel))
            self.assertEqual({link.split("#detail-")[1] for link in links.links}, {
                row["project_page_id"].replace(".", "-").replace(":", "-") for row in data["rows"]})
        html = render("19", report("19"))
        self.assertIn("-94 to +23", html)
        self.assertIn("+0.75", html)
        self.assertLess(html.index('class="card sensitive"'), html.index('class="card"'))

    def test_escaped_title_and_exact_quarters(self):
        data = report("19")
        data["rows"][0]["title"] = '<script>alert("x")</script>'
        html = render("19", data)
        self.assertIn('&lt;script&gt;', html)
        self.assertNotIn('<script', html)
        self.assertEqual(number("-19/4"), "-4.75")
        self.assertEqual(number("0"), "0")
        with self.assertRaises(ValueError):
            number("1/3")

    def test_cli_redirected_stdout_is_utf8_independent_of_encoding(self):
        root = Path(__file__).resolve().parents[1]
        for panel in ("10", "19"):
            expected = render(panel, report(panel)).encode("utf-8")
            self.assertTrue(any(byte > 127 for byte in expected))
            self.assertIn('<meta charset="utf-8">', expected.decode("utf-8"))
            for encoding in ("utf-8", "cp1251", "cp1252"):
                with self.subTest(panel=panel, encoding=encoding):
                    result = subprocess.run(
                        [sys.executable, "-m", "tools.m1_baseline_reader", panel],
                        cwd=root, env={**os.environ, "PYTHONIOENCODING": encoding},
                        capture_output=True, timeout=20, check=True,
                    )
                    self.assertEqual(result.stderr, b"")
                    self.assertEqual(result.stdout, expected)
