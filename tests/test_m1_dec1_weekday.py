"""Synthetic HTML controls plus two observed Dec 1 daily vectors."""
from datetime import timedelta
from hashlib import sha256
import unittest
from unittest.mock import patch

from tools import m1_weekday_sensitivity as weekday

ANGBAND = 'detail-ru-wikipedia-2214990'
RADIOMETER = 'detail-ru-wikipedia-2019476'
VECTORS = {
    ANGBAND: [7,5,14,4,5,15,6,8,4,8,9,7,4,9,8,8,6,9,2,17,5,9,8,12,13,6,7,7,9,10,14,8,14,9,9],
    RADIOMETER: [5,12,20,23,17,9,6,3,4,3,3,5,7,7,9,3,19,8,7,8,8,11,11,8,9,7,3,3,5,6,9,6,5,10,7],
}


def fixture(ids, start, vectors):
    return ''.join(f'<h3 id="heading-{key}">Synthetic {key}</h3>' + ''.join(
        f'<tr id="day-{key}-{d}"><th scope="row">{d}</th><td>{n}</td></tr>'
        for i, n in enumerate(vectors.get(key, [1]*35))
        for d in ((start + timedelta(days=i)).isoformat(),)) for key in sorted(ids)).encode()


class Dec1WeekdayTests(unittest.TestCase):
    def test_dec1_low_volume_and_correct_weekday_labels(self):
        raw = fixture(weekday.SIGNAL_IDS, weekday.SIGNAL_START, VECTORS)
        with patch.object(weekday, 'SIGNAL_PIN', sha256(raw).hexdigest()):
            report = weekday.extract(raw, 'dec1-signal')
            self.assertEqual(report, weekday.extract(raw, 'dec1-signal'))
        self.assertEqual((report['observation_start'], report['observation_end']), ('2026-10-28', '2026-12-01'))
        self.assertEqual(len(report['rows']), 10)
        rows = {r['id']: r for r in report['rows']}
        self.assertEqual((rows[ANGBAND]['latest_views'], rows[ANGBAND]['prior_median_exact']), (73, '111/2'))
        self.assertEqual(rows[ANGBAND]['median'], {'original':'35/2','min':'7','max':'21','direction_sensitive':False})
        self.assertEqual(rows[RADIOMETER]['adjacent'], {'original':'-4','min':'-11','max':'2','direction_sensitive':True})
        for row in rows.values():
            self.assertEqual([x['weekday'] for x in row['omissions']], ['Wednesday','Thursday','Friday','Saturday','Sunday','Monday','Tuesday'])
        html = weekday.render(report)
        self.assertEqual(html, weekday.render(report))
        self.assertIn('28 October–1 December 2026 UTC', html)
        self.assertIn('Latest complete week: 73 requests; prior four-week median: 55.5 requests.', html)
        self.assertIn(weekday.SIGNAL_ROUTE + '#' + ANGBAND, html)
        self.assertNotIn(weekday.ROUTE, html)

    def test_dec1_rejects_mismatched_pin_dates_and_cohort(self):
        raw = fixture(weekday.SIGNAL_IDS, weekday.SIGNAL_START, {})
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            weekday.extract(raw, 'dec1-signal')
        with patch.object(weekday, 'SIGNAL_PIN', sha256(raw).hexdigest()), self.assertRaisesRegex(ValueError, 'SHA-256'):
            weekday.extract(raw)
        with self.assertRaisesRegex(ValueError, 'unknown historical panel'):
            weekday.extract(raw, 'unknown')
        for bad in (raw.replace(b'<td>1</td>', b'<td>?</td>', 1),
                    raw.replace(b'2026-10-28', b'2026-10-27', 1),
                    raw.replace(b'detail-en-wikipedia-4444', b'detail-en-wikipedia-9999')):
            with self.subTest(bad=sha256(bad).hexdigest()), patch.object(weekday, 'SIGNAL_PIN', sha256(bad).hexdigest()), self.assertRaises(ValueError):
                weekday.extract(bad, 'dec1-signal')

    def test_default_nov28_contract(self):
        raw = fixture(weekday.IDS, weekday.START, {})
        with patch.object(weekday, 'PIN', sha256(raw).hexdigest()):
            report = weekday.extract(raw)
            self.assertEqual(report, weekday.extract(raw, 'nov28'))
        self.assertNotIn('latest_views', report['rows'][0])
        self.assertEqual(report['rows'][0]['omissions'][0]['weekday'], 'Sunday')
        self.assertIn('25 October–28 November 2026 UTC', weekday.render(report))
        self.assertIn(weekday.ROUTE, weekday.render(report))
