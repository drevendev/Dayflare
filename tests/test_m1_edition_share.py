"""Synthetic denominator tests; no provider retrieval or public acceptance."""
import json
import unittest
from unittest.mock import patch
from hashlib import sha256
from tools import m1_edition_share as share


def body(edition='en', values=None):
    if values is None:
        values = [1000] * 35
    return {'items': [{'project': edition + '.wikipedia', 'access': 'all-access',
                       'agent': 'user', 'granularity': 'daily',
                       'timestamp': d.replace('-', '') + '00', 'views': n}
                      for d, n in zip(share.DAYS, values)]}


def encoded(x):
    return json.dumps(x).encode()


class EditionShareTests(unittest.TestCase):
    def setUp(self):
        self.titles = {'en': [10] * 35, 'ru': [5] * 35}

    def test_ratio_of_sums_not_mean_daily_ratios(self):
        doc = body(values=[100] * 6 + [400] + [1000] * 28)
        result = share.compare(self.titles, {'en': encoded(doc)})
        row = result['editions']['en']['weeks'][0]
        self.assertEqual((row['title_views'], row['edition_views'], row['per_million_exact']),
                         (70, 1000, '70000'))
        self.assertEqual(result['editions']['ru']['weeks'][0]['title_views'], 35)
        self.assertIsNone(result['editions']['ru']['weeks'][0]['per_million_exact'])

    def test_raw_leader_can_have_lower_share(self):
        result = share.compare(self.titles, {'en': encoded(body()),
                                           'ru': encoded(body('ru', [100] * 35))})
        self.assertEqual(result['editions']['en']['weeks'][0]['per_million_exact'], '10000')
        self.assertEqual(result['editions']['ru']['weeks'][0]['per_million_exact'], '50000')

    def test_zero_title_and_missing_denominator_distinct(self):
        self.titles['en'] = [0] * 35
        row = share.compare(self.titles, {'en': encoded(body())})['editions']['en']['weeks'][0]
        self.assertEqual(row['per_million_exact'], '0')
        self.assertEqual(share.display_share('0'), '0.0000')
        self.assertEqual(share.display_share(None), 'Unavailable')

    def test_wrong_filter_date_duplicate_missing_or_invalid_total(self):
        for key, value in [('project', 'ru.wikipedia'), ('access', 'desktop'), ('agent', 'all-agents'),
                           ('granularity', 'monthly'), ('timestamp', '2026102500'),
                           ('timestamp', '2026102700'), ('views', 0), ('views', -1),
                           ('views', True), ('views', 1.5)]:
            with self.subTest(key=key, value=value):
                doc = body()
                doc['items'][0][key] = value
                with self.assertRaises(ValueError):
                    share.aggregate(encoded(doc), 'en')
        doc = body()
        doc['items'].pop()
        with self.assertRaises(ValueError):
            share.aggregate(encoded(doc), 'en')

    def test_duplicate_json_members_are_rejected_before_validation(self):
        valid = encoded(body())
        cases = [
            (b'"views": 1000', b'"views": 0, "views": 1000'),
            (b'"views": 1000', b'"views": 2000, "views": 1000'),
            (b'"views": 1000', b'"views": 1000, "views": 1000'),
            (b'"project": "en.wikipedia"', b'"project": "ru.wikipedia", "project": "en.wikipedia"'),
            (b'"items": [', b'"items": [], "items": ['),
            (b'"views": 1000', b'"views": 0, "vie\\u0077s": 1000'),
            (b'"views": 1000', b'"metadata": {"x": 1, "x": 2}, "views": 1000'),
        ]
        for original, duplicate in cases:
            with self.subTest(duplicate=duplicate):
                raw = valid.replace(original, duplicate, 1)
                self.assertNotEqual(raw, valid)
                self.assertEqual(share.aggregate(valid, 'en'), [1000] * 35)
                with self.assertRaisesRegex(ValueError, 'duplicate JSON object key'):
                    share.aggregate(raw, 'en')
                with self.assertRaisesRegex(ValueError, 'duplicate JSON object key'):
                    share.compare(self.titles, {'en': raw})

    def test_unique_escaped_key_and_nested_members_remain_valid(self):
        valid = encoded(body())
        alternate = valid.replace(b'"views": 1000',
                                  b'"metadata": {"views": 2}, "vie\\u0077s": 1000', 1)
        self.assertNotEqual(alternate, valid)
        self.assertEqual(share.aggregate(alternate, 'en'), share.aggregate(valid, 'en'))

    def test_reordered_aggregate_is_keyed_by_date(self):
        doc = body(values=list(range(100, 135)))
        doc['items'].reverse()
        self.assertEqual(share.aggregate(encoded(doc), 'en'), list(range(100, 135)))

    def test_title_cannot_exceed_basis(self):
        with self.assertRaises(ValueError):
            share.compare(self.titles, {'en': encoded(body(values=[1] * 35))})

    def test_pin_and_complete_exact_page_ids(self):
        html = ''.join(f'<tr id="day-detail-{ed}-wikipedia-{pid}-{d}"><th scope="row">{d}</th><td>10</td></tr>'
                       for ed, (pid, _) in share.PAIR.items() for d in share.DAYS).encode()
        with self.assertRaises(ValueError):
            share.extract(html)
        with patch.object(share, 'PIN', sha256(html).hexdigest()):
            self.assertEqual(share.extract(html), {'en': [10] * 35, 'ru': [10] * 35})
        short = html.replace(b'2026-10-26', b'2026-10-27', 2)
        with patch.object(share, 'PIN', sha256(short).hexdigest()):
            with self.assertRaises(ValueError):
                share.extract(short)

    def test_deterministic_html_and_provenance(self):
        result = share.compare(self.titles, {'en': encoded(body())})
        html = share.render(result)
        self.assertEqual(html, share.render(result))
        self.assertIn('Unavailable', html)
        self.assertIn('lang="ru"', html)
        self.assertIn('not unique readers', html)
        self.assertIn(share.PIN, html)
        self.assertIn(share.endpoint('en'), html)
        self.assertIn('scope="col"', html)

    def test_mobile_value_labels_and_latest_summary(self):
        result = share.compare(self.titles, {'en': encoded(body())})
        html = share.render(result)
        self.assertIn('Latest complete week · 23–29 November UTC', html)
        self.assertIn('<strong>EN</strong>: 70 title views · 10000.0000 per million', html)
        self.assertIn('<strong>RU</strong>: 35 title views · Unavailable per million', html)
        self.assertEqual(html.count('class="metric-value"'), 30)
        self.assertEqual(html.count('class="mobile-label" aria-hidden="true"'), 30)
        self.assertEqual(html.count('<table role="table">'), 2)
        self.assertIn('white-space:nowrap;overflow-wrap:normal', html)
        self.assertIn('grid-template-columns:repeat(2,minmax(0,1fr))', html)
