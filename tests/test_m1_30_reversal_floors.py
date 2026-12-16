"""Synthetic arithmetic controls, not source acquisition."""
import csv
from fractions import Fraction as F
from io import StringIO
import unittest
from tools.m1_30_reversal_floors import FLOORS, METRICS, PIN, classify, load, render


class ReversalFloorTests(unittest.TestCase):
    def test_exact_inclusive_floors(self):
        self.assertEqual(classify(F(-50), F(50), 1000, 1000, 50, 5), 'opposite')
        self.assertEqual(classify(F(-99, 2), 50, 1000, 1000, 50, 0), 'below_absolute')
        self.assertEqual(classify(-50, 50, 1001, 1000, 50, 5), 'below_relative')
        self.assertEqual(classify(F(-1, 2), F(1, 2), 10, 10, 0, 5), 'opposite')

    def test_distinct_zero_and_invalid_states(self):
        self.assertEqual(classify(0, 10, 0, 20, 0, 0), 'zero_transition')
        self.assertEqual(classify(0, 0, 0, 0, 0, 5), 'same')
        self.assertEqual(classify(-1, 1, 2, 0, 0, 1), 'undefined_relative')
        self.assertEqual(classify(-1, 1, 2, 0, 0, 0), 'opposite')
        with self.assertRaises(ValueError):
            classify(-1, 1, 2, 2, -1, 0)
        with self.assertRaises(ValueError):
            classify(-1, 1, -2, 2, 0, 0)
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            load(b'not the comparison')

    def test_detail_and_summary_agree(self):
        rows = [('en.wikipedia:1', 'en.wikipedia', 'Synthetic A', dict.fromkeys(METRICS, (-50, 50, 1000, 1000))),
                ('ru.wikipedia:2', 'ru.wikipedia', 'Synthetic B', dict.fromkeys(METRICS, (0, 10, 0, 20)))]
        def read(detail):
            raw = render(rows, detail=detail)
            self.assertEqual(raw, render(rows[::-1], detail=detail))
            return list(csv.DictReader(StringIO(raw.decode())))
        detail, summary = read(True), read(False)
        self.assertEqual(len(detail), len(FLOORS)*4)
        self.assertEqual(len(summary), len(FLOORS)*3)
        for s in summary:
            selected = [d for d in detail if all(d[k] == s[k] for k in ('absolute_floor', 'relative_percent_floor')) and (s['edition'] == 'all' or d['edition'] == s['edition'])]
            self.assertEqual(s['comparison_sha256'], PIN)
            for m in METRICS:
                self.assertEqual(int(s[m + '_opposite']), sum(d['metric'] == m and d['status'] == 'opposite' for d in selected))
                self.assertEqual(int(s[m + '_zero_transitions']), sum(d['metric'] == m and d['status'] == 'zero_transition' for d in selected))


if __name__ == '__main__':
    unittest.main()
