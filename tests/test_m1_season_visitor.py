"""Synthetic presentation controls; real pinned archive replay is a separate CLI run."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tools import m1_season_visitor as visitor


class SeasonVisitorTests(unittest.TestCase):
    def test_exact_signed_percent(self):
        for value, expected in [('1077/3215', '+33.50%'), ('-251/2249', '−11.16%'),
                                ('0', '0.00%'), ('1/100000', 'Between 0 and +0.01%'),
                                ('-1/100000', 'Between −0.01% and 0'),
                                (None, 'Unavailable (zero baseline)')]:
            self.assertEqual(visitor.percent(value), expected)
        self.assertEqual(visitor.exact_count('-753/2', True), '−376.5')
        self.assertEqual(visitor.exact_count('0', True), '0')

    def test_render_week_counts_and_zero_baseline(self):
        report = {'source': 'https://example.invalid/atlas', 'rows': [
            {'project': 'en.wikipedia', 'observed_current_page_id': 1, 'title': '<Synthetic>',
             'windows': [{'start': '2024-01-01', 'end': '2024-02-04', 'weekly': [0, 0, 0, 0, 7],
                          'latest': 7, 'prior_median_exact': '0', 'median_delta_exact': '7',
                          'adjacent_delta': 7, 'relative_lift_exact': None}]}]}
        html = visitor.render(report)
        self.assertEqual(html, visitor.render(report))
        self.assertIn('Unavailable (zero baseline)', html)
        self.assertIn('W5</span><strong>7</strong>', html)
        self.assertIn('&lt;Synthetic&gt;', html)
        self.assertIn('detail-en-wikipedia-1', html)
        self.assertNotIn('Exact ratio: None', html)

    def test_bad_archive_rejected_before_zip_parse(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'bad.zip'
            path.write_bytes(b'bad')
            with self.assertRaisesRegex(ValueError, 'archive pin mismatch'):
                visitor.replay(path)


if __name__ == '__main__':
    unittest.main()
