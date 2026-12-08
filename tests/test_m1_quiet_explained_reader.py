"""Synthetic reader tests; no new observations or upstream authenticity claim."""
import unittest
from itertools import product
from html.parser import HTMLParser

from tools import m1_quiet_explained_reader as reader
from tools import m1_quiet_weekday as weekday


class QuietReaderTests(unittest.TestCase):
    def fixture(self):
        profiles = ((20, 3, 3),)
        report = dict(method=weekday.METHOD, profile_method="quiet-recovery-sensitivity-v1",
                      observation_start="2024-07-22", observation_end="2024-08-25",
                      provenance="synthetic", source_zip_sha256="0"*64,
                      source_report_sha256="1"*64, scope="Synthetic only")
        weeks = [4957,4377,3133,3141,3458]
        # Synthetic six-day values reproduce the previously reported arithmetic control.
        daily = [n for w in weeks for n in [w,0,0,0,0,0,1000]]
        report["rows"] = [{"id": "synthetic", "variants": weekday.variants(daily, profiles)}]
        return report, profiles, {"synthetic": "Example <script>"}

    def test_exact_margins_and_escape(self):
        args = self.fixture()
        html = reader.render(*args)
        self.assertEqual(html, reader.render(*args))
        self.assertIn("SYNTHETIC TEST FIXTURE", html)
        self.assertIn("-169/4 (fails)", html)
        self.assertIn("Omit Sun: No match: Recovery floor (-169/4)", html)
        self.assertIn("Example &lt;script&gt;", html)
        self.assertNotIn("<script>", html)
        self.assertEqual(html.count('<th scope="row">'), 8)
        self.assertEqual(html.count('<details open>'), 1)
        self.assertIn('tabindex="0" role="region"', html)
        HTMLParser().feed(html)

    def test_complete_grid(self):
        report, _, _ = self.fixture()
        profiles = tuple(product((20,100), (1,2,3), (3,4)))
        daily = [100]*14 + [10]*14 + [80]*7
        titles = {f"case-{i}": f"Case {i}" for i in range(5)}
        report["rows"] = [{"id": key, "variants": weekday.variants(daily, profiles)} for key in titles]
        html = reader.render(report, profiles, titles)
        self.assertIn("480 experimental scenarios", html)
        self.assertEqual(html.count('<th scope="row">'), 480)
        self.assertEqual(html.count('<table>'), 60)
        self.assertEqual(html.count('<td class="'), 1920)

    def test_explanation_and_title_language(self):
        report, profiles, titles = self.fixture()
        html = reader.render(report, profiles, titles, languages={"synthetic": "ru"})
        for phrase in ("arithmetic mean of W1 and W2", "min(W1, W2)",
                       "Reference × quiet fraction (q/4) − max(W3, W4)",
                       "W5 − max(W3, W4)", "W5 − reference × recovery fraction (r/4)"):
            self.assertIn(phrase, html)
        self.assertIn('<summary><span lang="ru">Example &lt;script&gt;</span> · RU</summary>', html)
        self.assertIn('<caption><span lang="ru">Example &lt;script&gt;</span> · RU', html)
        with self.assertRaisesRegex(ValueError, "language inventory"):
            reader.render(report, profiles, titles, languages={"synthetic": 'ru" onclick="x'})

    def test_matching_profile_focus_keeps_failures_and_original_scope(self):
        report, profiles, titles = self.fixture()
        titles["flat"] = "Flat"
        report["rows"].append({"id": "flat", "variants": weekday.variants([100]*35, profiles)})
        default = reader.render(report, profiles, titles)
        self.assertEqual(default, reader.render(report, profiles, titles, matches_only=False))
        focused = reader.render(report, profiles, titles, matches_only=True)
        self.assertIn("1 of 2 title/profile groups shown", focused)
        self.assertIn("1 of 2 title queries shown", focused)
        self.assertIn("16 experimental scenarios", focused)
        self.assertIn("Omit Sun: No match: Recovery floor (-169/4)", focused)
        self.assertEqual(focused.count('<th scope="row">'), 8)
        self.assertEqual(focused.count('<table>'), 1)
        self.assertIn('<details class="title" open>', focused)
        self.assertNotIn(">Flat</span>", focused)

    def test_matching_focus_empty_and_validation_before_filter(self):
        report, profiles, titles = self.fixture()
        report["rows"][0]["variants"] = weekday.variants([100]*35, profiles)
        focused = reader.render(report, profiles, titles, matches_only=True)
        self.assertIn("0 of 1 title/profile groups shown", focused)
        self.assertIn("No experimental profile matches any variant", focused)
        self.assertNotIn("<table>", focused)
        report["rows"][0]["variants"]["Sun"]["matched"] = [[20,3,3]]
        with self.assertRaisesRegex(ValueError, "disagrees"):
            reader.render(report, profiles, titles, matches_only=True)

    def test_bad_match_fails_closed(self):
        report, profiles, titles = self.fixture()
        report["rows"][0]["variants"]["Sun"]["matched"] = [[20,3,3]]
        with self.assertRaisesRegex(ValueError, "disagrees"):
            reader.render(report, profiles, titles)

    def test_wrong_title_inventory_fails(self):
        report, profiles, _ = self.fixture()
        with self.assertRaisesRegex(ValueError, "inventory"):
            reader.render(report, profiles, {})

    def test_bad_archive_fails(self):
        with self.assertRaisesRegex(ValueError, "ZIP mismatch"):
            reader.build(b"invalid")
