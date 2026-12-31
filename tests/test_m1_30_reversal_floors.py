"""Synthetic arithmetic controls, not source acquisition."""
import csv
from fractions import Fraction as F
from io import StringIO
import unittest
from pathlib import Path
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


    def test_undefined_relative_counts_reconcile_with_detail(self):
        rows = [
            ('en.wikipedia:1', 'en.wikipedia', 'A, "B"',
             {'median': (-1, 1, 2, 0), 'previous_week': (0, 1, 1, 0)}),
            ('ru.wikipedia:2', 'ru.wikipedia', 'Synthetic control',
             dict.fromkeys(METRICS, (-1, 1, 2, 2))),
        ]

        def read(raw):
            return list(csv.DictReader(StringIO(raw.decode('utf-8'), newline='')))

        def reconcile(detail, summary):
            self.assertEqual(len(detail), len(FLOORS) * 4)
            self.assertEqual(len(summary), len(FLOORS) * 3)
            for s in summary:
                selected = [d for d in detail
                            if all(d[k] == s[k] for k in ('absolute_floor', 'relative_percent_floor'))
                            and (s['edition'] == 'all' or d['edition'] == s['edition'])]
                for metric in METRICS:
                    self.assertEqual(int(s[metric + '_undefined_relative']),
                                     sum(d['metric'] == metric and d['status'] == 'undefined_relative'
                                         for d in selected))

        # Exercise each summary column with a nonzero count, not just zeros.
        for undefined, transition in (METRICS, METRICS[::-1]):
            with self.subTest(undefined_metric=undefined):
                sample = [(identity, edition, title,
                           {undefined: metrics['median'], transition: metrics['previous_week']})
                          for identity, edition, title, metrics in rows]
                detail = read(render(sample, detail=True))
                summary = read(render(sample))
                reconcile(detail, summary)
                for d in detail:
                    if d['project_page_id'] == 'en.wikipedia:1':
                        self.assertEqual(d['title'], 'A, "B"')
                by_detail = {(d['absolute_floor'], d['relative_percent_floor'],
                              d['edition'], d['metric']): d['status'] for d in detail}
                self.assertEqual(by_detail['0', '1', 'en.wikipedia', undefined], 'undefined_relative')
                self.assertEqual(by_detail['0', '1', 'en.wikipedia', transition], 'zero_transition')
                self.assertEqual(by_detail['0', '0', 'en.wikipedia', undefined], 'opposite')
                by_summary = {(s['absolute_floor'], s['relative_percent_floor'], s['edition']): s
                              for s in summary}
                column = undefined + '_undefined_relative'
                for edition, count in (('all', '1'), ('en.wikipedia', '1'), ('ru.wikipedia', '0')):
                    self.assertEqual(by_summary['0', '1', edition][column], count)
                    self.assertEqual(by_summary['0', '0', edition][column], '0')
                # Simulate dropping the nonzero count during summary serialization.
                altered = [dict(s) for s in summary]
                victim = next(s for s in altered if (s['absolute_floor'], s['relative_percent_floor'],
                                                       s['edition']) == ('0', '1', 'en.wikipedia'))
                victim[column] = '0'
                with self.assertRaises(AssertionError):
                    reconcile(detail, altered)


    def test_comparison_quickstart_links_and_scope(self):
        root = Path(__file__).resolve().parents[1]
        readme = (root / "README.md").read_text(encoding="utf-8")
        section = readme.split("### Newer 30-title historical candidate (8 December 2026) — not published", 1)[1].split("\n## ", 1)[0]
        for expected in (
            "docs/M1_30_SOURCE_CAPSULE.md#compare-two-overlapping-dated-30-title-source-windows",
            "docs/M1_30_REVERSAL_FLOORS.md",
            "540 identical title/date observations",
            "24 December 2026 at 15:25 UTC",
            "36 summary rows, 720 detail rows",
            "not recommended thresholds",
            "not independent samples",
            "No new requests or public deployment is implied",
        ):
            self.assertIn(expected, section)
        self.assertLess(section.index("**Compare November"), section.index("**Test how large"))
        self.assertLess(section.index("**Test how large"), section.index("**Inspect weekday sensitivity"))
        self.assertLess(section.index("**Test how large"), section.index("**Check whether reversals"))
        self.assertLess(section.index("**Check whether reversals"), section.index("**Inspect weekday sensitivity"))
        for expected in (
            "docs/M1_30_SOURCE_CAPSULE.md#reproduce-matched-weekday-reversals-after-the-november-original-expires",
            "480-row matched-UTC-weekday reversal CSV",
            "retained November capsule and the December 8 original ZIP",
            "10 of 14 strict median reversals and 8 of 13 strict previous-week reversals",
            "six-day totals only with six-day totals",
        ):
            self.assertIn(expected, section)

        guide = (root / "docs/M1_30_SOURCE_CAPSULE.md").read_text(encoding="utf-8")
        self.assertIn("### Compare two overlapping dated 30-title source windows", guide)
        self.assertIn("### Reproduce matched-weekday reversals after the November original expires", guide)
        self.assertIn("--earlier-capsule", guide)
        self.assertIn("weekday-reversals.csv", guide)
        floors = (root / "docs/M1_30_REVERSAL_FLOORS.md").read_text(encoding="utf-8")
        self.assertIn(PIN, floors)
        producer = guide.split("### Compare two overlapping dated 30-title source windows", 1)[1].split("```sh\n", 1)[1].split("\n```", 1)[0].splitlines()[0].split()
        self.assertEqual(producer[:3], ["python", "-m", "tools.m1_30_window_compare"])
        output = producer[5]
        self.assertEqual(output, "window-comparison.csv")
        self.assertIn("M1_30_SOURCE_CAPSULE.md#compare-two-overlapping-dated-30-title-source-windows", floors)
        self.assertIn(f"python -m tools.m1_30_reversal_floors {output} summary.csv", floors)
        self.assertIn(f"python -m tools.m1_30_reversal_floors {output} details.csv --details", floors)


if __name__ == '__main__':
    unittest.main()
