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

    def test_title_language_is_scoped_to_escaped_title(self):
        report = self.report([10, 12, 14, 16, 30])
        report["rows"].append(dict(id="detail-ru-wikipedia-2",
                                   title="Шахматы & <игра>", weeks=[10]*5))
        html = render_html(report, measure, scenarios)
        self.assertIn('<html lang="en">', html)
        self.assertIn('<summary><span lang="en">&lt;Example&gt;</span> (EN)<span class="metrics">', html)
        self.assertIn('<summary><span lang="ru">Шахматы &amp; &lt;игра&gt;</span> (RU)<span class="metrics">', html)
        self.assertEqual(html.count('lang="ru"'), 1)
        self.assertEqual(html.count('lang="en"'), 2)
        self.assertNotIn('<игра>', html)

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
