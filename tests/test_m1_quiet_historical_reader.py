"""Synthetic controls for the historical reader; no claim of real acquisition."""
import unittest
from tools import m1_quiet_historical_reader as reader
from tools import m1_quiet_historical as historical
from test_m1_quiet_historical import fixture


class QuietHistoricalReaderTests(unittest.TestCase):
    def test_synthetic_result_and_exact_counts(self):
        report = historical.report(fixture())
        html = reader.render(report)
        self.assertEqual(html, reader.render(report))
        self.assertIn("8 of 12 experimental profiles", html)
        self.assertIn("1 of 5 selected title queries", html)
        self.assertIn("SYNTHETIC TEST FIXTURE", html)
        self.assertEqual(html.count('class="card"'), 5)
        self.assertEqual(html.count('class="bar"'), 25)
        self.assertIn('href="#en-f1-season"', html)
        self.assertIn('lang="ru"', html)
        self.assertIn("700", html)
        self.assertIn("210", html)
        self.assertIn("this title only", html)
        self.assertIn("2024-07-22", html)
        self.assertNotIn(reader.ARTIFACT, html)

    def test_reject_unpinned_archive(self):
        for raw in (b"", b"x"*4697, b"x"*4698):
            with self.subTest(length=len(raw)), self.assertRaisesRegex(ValueError, "ZIP mismatch"):
                reader.build(raw)

    def test_zero_result_is_not_a_classification(self):
        report = historical.report(fixture())
        for row in report["rows"]:
            row["weeks"] = [0]*5
        from tools.m1_quiet_sensitivity import summarize
        report["profiles"] = summarize(report["rows"])
        report["matched_title_queries"] = []
        html = reader.render(report)
        self.assertIn("0 of 12 experimental profiles", html)
        self.assertIn("0 of 5 selected title queries", html)
        self.assertIn("Thresholds remain unfrozen", html)
        self.assertEqual(html.count('width:0.000000%'), 25)
