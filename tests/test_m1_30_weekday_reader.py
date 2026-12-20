import unittest
from tools.m1_30_weekday_reader import DAYS, METRICS, load, render


def fixture():
    return [dict(project_page_id=f'en.wikipedia:{i}', title='<Synthetic>', subject='culture',
                 metric=m, omitted_utc_weekday=d, earlier_delta='-1/2', later_delta='1', status='opposite')
            for i in range(30) for m in METRICS for d in DAYS]


class WeekdayReaderTests(unittest.TestCase):
    def test_exact_grid_and_escaping(self):
        rows = fixture()
        html = render(rows).decode()
        self.assertEqual(html.count('<article>'), 30)
        self.assertEqual(html.count('<details>'), 60)
        self.assertEqual(html.count('<tr><th scope="row">'), 480)
        self.assertEqual(html.count('30 / 30'), 2)
        self.assertIn('&lt;Synthetic&gt;', html)
        self.assertNotIn('<Synthetic>', html)
        self.assertNotIn('<script', html)
        self.assertEqual(render(rows), render(list(reversed(rows))))

    def test_matched_weekday_method_visible_before_summaries(self):
        html = render(fixture()).decode()
        explanation = 'Each omission removes the same actual UTC weekday from all ten weeks (five per window).'
        self.assertEqual(html.count(explanation), 1)
        self.assertLess(html.index(explanation), html.index('<div class="tiles">'))
        self.assertIn('Compare seven-day totals with seven-day totals, and six-day totals with six-day totals.', html)

    def test_open_table_spacing_preserves_visible_focus(self):
        html = render(fixture()).decode()
        self.assertIn('summary:focus-visible,a:focus-visible{outline:3px solid #126b9a;outline-offset:3px}', html)
        self.assertIn('details[open] > table{margin-top:8px}', html)
        self.assertEqual(html.count('<details>'), 60)
        self.assertEqual(html.count('<tr><th scope="row">'), 480)

    def test_missing_duplicate_and_bad_sign(self):
        rows = fixture()
        for bad in (rows[:-1], rows + rows[:1]):
            with self.assertRaises(ValueError):
                render(bad)
        rows[0]['status'] = 'same'
        with self.assertRaises(ValueError):
            render(rows)

    def test_wrong_pin(self):
        with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
            load(b'not the verified CSV')

    def test_distinct_omission_only_and_zero_transition(self):
        rows = fixture()
        rows[0].update(earlier_delta='0', status='zero_transition')
        html = render(rows).decode()
        self.assertIn('Omission-only reversal (7/7 omissions)', html)
        self.assertIn('zero transition', html)
        self.assertIn('29 / 29', html)
