"""Exact D02 sensitivity stress tests, with retained real counterexamples."""
from fractions import Fraction
from itertools import product
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import unittest

from tools.m1_baseline_sensitivity import PANELS, ROOT, diagnose, report


class BaselineSensitivityTests(unittest.TestCase):
    def test_exhaustive_small_counts(self):
        for weeks in product(range(4), repeat=5):
            prior, latest = weeks[:4], weeks[4]
            deltas = [latest - median(prior[:i] + prior[i+1:]) for i in range(4)]
            result = diagnose(weeks)
            self.assertEqual(result["leave_one_out_min_delta"], min(deltas))
            self.assertEqual(result["leave_one_out_max_delta"], max(deltas))
            self.assertEqual(result["direction_sensitive"],
                             len({(d > 0) - (d < 0) for d in deltas}) > 1)
            self.assertEqual(Fraction(result["mean_delta_exact"]),
                             latest - Fraction(sum(prior), 4))

    def test_missing_invalid_and_zero_boundaries(self):
        for bad in (None, [], [1]*4, [1]*6, [1,2,3,4,None],
                    [1,2,3,4,True], [1,2,3,4,-1], [1,2,3,4,1.0]):
            self.assertIsNone(diagnose(bad))
        self.assertTrue(diagnose([1,2,3,4,2])["direction_sensitive"])
        self.assertTrue(diagnose([1,2,3,4,3])["direction_sensitive"])
        self.assertFalse(diagnose([0,0,0,0,0])["direction_sensitive"])
        self.assertFalse(diagnose([0,0,0,0,1])["direction_sensitive"])

    def test_real_panels(self):
        ten, nineteen = report("10"), report("19")
        self.assertEqual((ten["coverage"], ten["direction_sensitive_count"],
                          ten["mean_direction_differs_count"]), (10,0,0))
        self.assertEqual((nineteen["coverage"], nineteen["direction_sensitive_count"],
                          nineteen["mean_direction_differs_count"]), (19,4,2))
        expected = {
            "en.wikipedia:34526": (-94,23,"-309/2"),
            "ru.wikipedia:24522": (-17,16,"3/4"),
            "ru.wikipedia:128613": (-29,34,"-19/4"),
            "ru.wikipedia:5601656": (-2,6,"5/2"),
        }
        self.assertEqual({
            row["project_page_id"]: (row["leave_one_out_min_delta"],
                                    row["leave_one_out_max_delta"], row["mean_delta_exact"])
            for row in nineteen["rows"] if row["direction_sensitive"]
        }, expected)
        self.assertEqual(ten, report("10"))
        self.assertEqual(nineteen, report("19"))

    def test_modified_input_is_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = PANELS["10"][0]
            target = root / path
            target.parent.mkdir()
            target.write_bytes((ROOT / path).read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "blob mismatch"):
                report("10", root)
