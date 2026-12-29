import unittest
from fractions import Fraction
from tools.m1_one_request_sensitivity import measure, scenarios
from tools.m1_one_request_view import render_html


class OneRequestViewTests(unittest.TestCase):
    def report(self, weeks):
        return dict(source='artifact & evidence', source_html_sha256='a'*64,
                    observation_start='2026-11-21', observation_end='2026-12-25',
                    rows=[dict(id='detail-en-wikipedia-1', title='<Example>', weeks=weeks)])

    def render(self, weeks):
        return render_html(self.report(weeks), measure, scenarios)

    def test_equal_totals_change_direction(self):
        html = self.render([10]*5)
        self.assertIn('Median direction changes: 1/1', html)
        self.assertIn('Prior-week direction changes: 1/1', html)
        self.assertIn('10 hypothetical variants', html)
        self.assertEqual(html.count('<tr>'), 12)

    def test_stable_and_escaped(self):
        html = self.render([10, 12, 14, 16, 30])
        self.assertIn('Median direction changes: 0/1', html)
        self.assertIn('Prior-week direction changes: 0/1', html)
        self.assertIn('&lt;Example&gt;', html)
        self.assertNotIn('<Example>', html)
        self.assertEqual(html, self.render([10, 12, 14, 16, 30]))

    def test_source_disclosure_precedes_cards(self):
        html = self.render([10, 12, 14, 16, 30])
        disclosure = '<p class="source-summary">Local diagnostic — not a public release. Source reader: <code>artifact &amp; evidence</code>.</p>'
        self.assertIn(disclosure, html)
        self.assertLess(html.index(disclosure), html.index('<details '))
        self.assertIn('<h2>Provenance</h2>', html)
        self.assertIn('<code>' + 'a'*64 + '</code>', html)
        self.assertNotIn('<script', html)

    def test_zero_excludes_negative_counts(self):
        html = self.render([0]*5)
        self.assertIn('5 hypothetical variants', html)
        self.assertEqual(html.count('<tr>'), 7)

    def test_invalid_fails(self):
        with self.assertRaises(ValueError):
            self.render([1, 2, 3, 4, -1])
