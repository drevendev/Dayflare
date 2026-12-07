"""Dec 3 weekday diagnostics: observed vectors in an otherwise synthetic panel."""
from datetime import timedelta
from hashlib import sha256
import unittest
from unittest.mock import patch

from tools import m1_weekday_sensitivity as weekday

VECTORS = {
    'detail-en-wikipedia-7239234': [332,327,300,321,282,309,355,328,305,303,404,579,508,424,366,380,315,354,399,434,368,346,297,341,326,346,295,306,345,316,318,316,327,330,328],
    'detail-ru-wikipedia-1016844': [31,25,24,49,41,33,28,28,26,27,35,61,50,37,26,38,33,34,29,33,33,37,40,46,46,44,29,38,35,35,25,43,35,45,26],
    'detail-ru-wikipedia-7817': [101,104,121,115,107,74,169,194,147,115,117,129,121,136,120,127,153,140,128,120,138,115,99,133,100,115,116,105,102,107,117,186,142,120,117],
}


def fixture():
    return ''.join(f'<h3 id="heading-{key}">Synthetic {key}</h3>' + ''.join(
        f'<tr id="day-{key}-{d}"><th scope="row">{d}</th><td>{n}</td></tr>'
        for i, n in enumerate(VECTORS.get(key, [1]*35))
        for d in ((weekday.DEC03_START + timedelta(days=i)).isoformat(),))
        for key in sorted(weekday.IDS)).encode()


class Dec03WeekdayTests(unittest.TestCase):
    def test_dec03_observed_direction_changes_and_dates(self):
        raw = fixture()
        with patch.object(weekday, 'DEC03_PIN', sha256(raw).hexdigest()):
            report = weekday.extract(raw, 'dec03')
            self.assertEqual(report, weekday.extract(raw, 'dec03'))
        self.assertEqual((report['observation_start'], report['observation_end']),
                         ('2026-10-30', '2026-12-03'))
        rows = {r['id']: r for r in report['rows']}
        self.assertEqual(len(rows), 10)
        en = rows['detail-en-wikipedia-7239234']
        ru = rows['detail-ru-wikipedia-1016844']
        camera = rows['detail-ru-wikipedia-7817']
        self.assertEqual(en['adjacent'], {'original':'23','min':'-12','max':'46','direction_sensitive':True})
        self.assertEqual(ru['median'], {'original':'-7/2','min':'-13','max':'9','direction_sensitive':True})
        self.assertEqual(camera['median'], {'original':'65/2','min':'-59/2','max':'123/2','direction_sensitive':True})
        self.assertEqual((en['latest_views'], en['prior_median_exact']), (2280, '4873/2'))
        self.assertEqual(sum(r['median']['direction_sensitive'] for r in rows.values()), 2)
        self.assertEqual(sum(r['adjacent']['direction_sensitive'] for r in rows.values()), 1)
        for row in rows.values():
            self.assertEqual([x['weekday'] for x in row['omissions']],
                             ['Friday','Saturday','Sunday','Monday','Tuesday','Wednesday','Thursday'])
        html = weekday.render(report)
        self.assertEqual(html, weekday.render(report))
        self.assertIn('30 October–3 December 2026 UTC', html)
        self.assertIn('2/10 median directions; 1/10 adjacent-week directions change.', html)
        self.assertIn(weekday.DEC03_ROUTE + '#' + en['id'], html)
        self.assertNotIn(weekday.ROUTE, html)

    def test_dec03_pin_and_complete_cohort_fail_closed(self):
        raw = fixture()
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            weekday.extract(raw, 'dec03')
        with patch.object(weekday, 'DEC03_PIN', sha256(raw).hexdigest()):
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                weekday.extract(raw, 'nov28')
        for bad in (raw.replace(b'<td>1</td>', b'<td>?</td>', 1),
                    raw.replace(b'2026-10-30', b'2026-10-29', 1),
                    raw.replace(b'detail-en-wikipedia-6644', b'detail-en-wikipedia-9999')):
            with self.subTest(digest=sha256(bad).hexdigest()), patch.object(weekday, 'DEC03_PIN', sha256(bad).hexdigest()), self.assertRaises(ValueError):
                weekday.extract(bad, 'dec03')
