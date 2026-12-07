"""Synthetic controls and one previously reported weekly-count example; no new observations."""
import csv
from fractions import Fraction
from io import StringIO
from itertools import product
import unittest

from tools import m1_quiet_weekday as weekday

PROFILES = tuple(product((20, 100), (1, 2, 3), (3, 4)))


def fixture(weeks):
    report = dict(method=weekday.METHOD, profile_method="quiet-recovery-sensitivity-v1",
                  observation_start="2024-07-22", observation_end="2024-08-25",
                  provenance="synthetic_injected_not_upstream_evidence",
                  source_zip_sha256="0"*64, source_report_sha256="1"*64, scope="Synthetic only")
    daily = [n for w in weeks for n in ([w]+[0]*6)]
    report["rows"] = [{"id": "synthetic", "variants": weekday.variants(daily, PROFILES)}]
    return report


class QuietExplanationTests(unittest.TestCase):
    def test_sunday_recovery_shortfall(self):
        margins, failed = weekday.decision_margins([4957,4377,3133,3141,3458], 6, (20,3,3))
        self.assertEqual(margins[-1], Fraction(-169,4))
        self.assertEqual(failed, ["recovery_floor"])

    def test_equality_and_strict_boundary(self):
        margins, failed = weekday.decision_margins([100,100,75,75,75], 7, (100,3,3))
        self.assertEqual(margins, (0,0,0,0))
        self.assertEqual(failed, ["strict_increase"])
        self.assertEqual(weekday.decision_margins([100,100,75,75,76], 7, (100,3,3))[1], [])

    def test_exact_oracle(self):
        for weeks in product((0,17,20,75,100), repeat=5):
            for days in (6,7):
                for floor,q,r in PROFILES:
                    _, failed = weekday.decision_margins(weeks, days, (floor,q,r))
                    expected = min(weeks[:2])*7 >= floor*days and 8*max(weeks[2:4]) <= q*sum(weeks[:2]) and weeks[4] > max(weeks[2:4]) and 8*weeks[4] >= r*sum(weeks[:2])
                    self.assertEqual(not failed, expected)

    def test_export_preserves_original_columns(self):
        report = fixture([100,100,50,50,80])
        original = list(csv.DictReader(StringIO(weekday.render_csv(report, PROFILES))))
        text = weekday.render_csv(report, PROFILES, explain=True)
        self.assertEqual(text, weekday.render_csv(report, PROFILES, explain=True))
        explained = list(csv.DictReader(StringIO(text)))
        self.assertEqual(len(explained), 96)
        self.assertEqual([{k: row[k] for k in original[0]} for row in explained], original)
        self.assertTrue(all((row["matched"] == "1") == (not row["failed_constraints"]) for row in explained))
        self.assertTrue(any("/" in row["earlier_activity_margin_requests"] for row in explained))

    def test_mismatch_and_invalid_input_rejected(self):
        report = fixture([100,100,50,50,80])
        report["rows"][0]["variants"]["full"]["matched"] = []
        with self.assertRaisesRegex(ValueError, "disagrees"):
            weekday.render_csv(report, PROFILES, explain=True)
        for weeks, days, profile in (([0]*4,7,(20,1,3)), ([True]*5,7,(20,1,3)),
                                     ([0]*5,5,(20,1,3)), ([0]*5,7,(20,0,3))):
            with self.assertRaises(ValueError):
                weekday.decision_margins(weeks, days, profile)
