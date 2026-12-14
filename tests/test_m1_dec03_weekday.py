"""Dec 3 weekday diagnostics: observed vectors in an otherwise synthetic panel."""
from datetime import timedelta
from hashlib import sha256
import unittest
import csv
import json
from contextlib import redirect_stdout, redirect_stderr
from fractions import Fraction
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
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

    def test_exact_csv_matches_all_diagnostic_scenarios(self):
        raw = fixture()
        with patch.object(weekday, 'DEC03_PIN', sha256(raw).hexdigest()):
            report = weekday.extract(raw, 'dec03')
        csv_text = weekday.render_csv(report)
        self.assertEqual(csv_text, weekday.render_csv(report))
        rows = list(csv.DictReader(StringIO(csv_text)))
        self.assertEqual(len(rows), 80)
        self.assertEqual(len({(r['title_history_id'], r['omitted_utc_weekday']) for r in rows}), 80)
        for expected in report['rows']:
            group = [r for r in rows if r['title_history_id'] == expected['id']]
            self.assertEqual([r['omitted_utc_weekday'] for r in group],
                             ['none', *[o['weekday'] for o in expected['omissions']]])
            self.assertEqual([r['days_per_week'] for r in group], ['7'] + ['6']*7)
            original = (Fraction(expected['median']['original']), Fraction(expected['adjacent']['original']))
            scenarios = [original, *[(Fraction(o['median']), Fraction(o['adjacent']))
                                     for o in expected['omissions']]]
            for row, (median, prior) in zip(group, scenarios):
                self.assertEqual(row['source_html_sha256'], report['source_html_sha256'])
                self.assertEqual(row['source'], weekday.DEC03_ROUTE)
                self.assertEqual((row['observation_start'], row['observation_end']),
                                 ('2026-10-30', '2026-12-03'))
                self.assertEqual(row['title'], expected['title'])
                self.assertEqual(row['edition'], expected['id'].split('-')[1])
                self.assertEqual(Fraction(int(row['median_delta_numerator']),
                                          int(row['median_delta_denominator'])), median)
                self.assertEqual(int(row['prior_week_delta_requests']), prior)
                self.assertEqual(int(row['median_direction_changed']),
                                 (median > 0) - (median < 0) != (original[0] > 0) - (original[0] < 0))
                self.assertEqual(int(row['prior_week_direction_changed']),
                                 (prior > 0) - (prior < 0) != (original[1] > 0) - (original[1] < 0))

    def test_csv_cli_is_opt_in_and_formats_are_exclusive(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'fixture.html'
            raw = fixture()
            path.write_bytes(raw)
            with patch.object(weekday, 'DEC03_PIN', sha256(raw).hexdigest()):
                report = weekday.extract(raw, 'dec03')
                for args, expected in ((['--csv'], weekday.render_csv(report)),
                                       (['--html'], weekday.render(report) + '\n'),
                                       ([], json.dumps(report, ensure_ascii=True, indent=2) + '\n')):
                    stdout = StringIO()
                    with patch('sys.argv', ['weekday', str(path), '--panel', 'dec03', *args]), redirect_stdout(stdout):
                        weekday.main()
                    self.assertEqual(stdout.getvalue(), expected)
                with patch('sys.argv', ['weekday', str(path), '--html', '--csv']), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
                    weekday.main()
                self.assertEqual(exc.exception.code, 2)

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


class Dec08WeekdayTests(unittest.TestCase):
    """One observed Photography vector; all other histories are synthetic."""

    def fixture(self):
        photo = 'detail-en-wikipedia-23604'
        values = [1060,836,935,720,724,930,819,1012,994,1247,757,750,924,1043,
                  1184,2557,1808,547,576,669,642,559,813,818,819,930,994,846,
                  832,824,761,755,974,1108,1043]
        return ''.join(f'<h3 id="heading-{key}">Synthetic {key}</h3>' + ''.join(
            f'<tr id="day-{key}-{d}"><th scope="row">{d}</th><td>{n}</td></tr>'
            for i, n in enumerate(values if key == photo else [1]*35)
            for d in ((weekday.DEC08_START + timedelta(days=i)).isoformat(),))
            for key in sorted(weekday.DEC08_IDS)).encode()

    def test_dec08_exact_scenarios_and_artifact_only_render(self):
        raw = self.fixture()
        with patch.object(weekday, 'DEC08_PIN', sha256(raw).hexdigest()):
            report = weekday.extract(raw, 'dec08')
            self.assertEqual(report, weekday.extract(raw, 'dec08'))
        self.assertEqual((report['observation_start'], report['observation_end']),
                         ('2026-11-04', '2026-12-08'))
        self.assertEqual(len(report['rows']), 30)
        photo = next(r for r in report['rows'] if r['id'] == 'detail-en-wikipedia-23604')
        self.assertEqual(photo['median'], {'original':'-157/2','min':'-631/2','max':'503/2',
                                           'direction_sensitive':True})
        self.assertEqual(photo['adjacent'], {'original':'518','min':'245','max':'582',
                                             'direction_sensitive':False})
        self.assertEqual((photo['latest_views'], photo['prior_median_exact']), (6297, '12751/2'))
        self.assertEqual([o['weekday'] for o in photo['omissions']],
                         ['Wednesday','Thursday','Friday','Saturday','Sunday','Monday','Tuesday'])
        self.assertEqual([(o['median'], o['adjacent']) for o in photo['omissions']],
                         [('-5/2','245'),('166','507'),('503/2','575'),('-95','582'),
                          ('-631/2','474'),('-519/2','404'),('-381/2','321')])
        html = weekday.render(report)
        self.assertIn('Extract historical/index.html', html)
        self.assertIn(weekday.DEC08_SOURCE, html)
        self.assertNotIn(weekday.DEC08_SOURCE + '#', html)
        self.assertNotIn('Inspect exact seven-day history', html)
        self.assertIn('1/30 median directions; 0/30 adjacent-week directions change.', html)
        rows = list(csv.DictReader(StringIO(weekday.render_csv(report))))
        self.assertEqual(len(rows), 240)
        self.assertEqual(len({(r['title_history_id'], r['omitted_utc_weekday']) for r in rows}), 240)
        self.assertEqual({r['source'] for r in rows}, {weekday.DEC08_SOURCE})
        self.assertEqual(sum(r['days_per_week'] == '7' for r in rows), 30)
        self.assertEqual(sum(r['days_per_week'] == '6' for r in rows), 210)

    def test_dec08_sensitive_index_links_and_zero_state(self):
        from html.parser import HTMLParser

        class Navigation(HTMLParser):
            def __init__(self):
                super().__init__()
                self.ids = []
                self.hrefs = []
            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if 'id' in attrs:
                    self.ids.append(attrs['id'])
                if tag == 'a' and attrs.get('href', '').startswith('#'):
                    self.hrefs.append(attrs['href'])

        raw = self.fixture()
        with patch.object(weekday, 'DEC08_PIN', sha256(raw).hexdigest()):
            report = weekday.extract(raw, 'dec08')
        photo = next(r for r in report['rows'] if r['id'] == 'detail-en-wikipedia-23604')
        photo['title'] = 'Synthetic <x> & title'
        html = weekday.render(report)
        parsed = Navigation()
        parsed.feed(html)
        self.assertIn('1 of 30 histories change direction', html)
        self.assertIn('Synthetic &lt;x&gt; &amp; title', html)
        self.assertIn('</a> — Four-week median</li>', html)
        self.assertEqual(len(parsed.ids), len(set(parsed.ids)))
        self.assertEqual(set(parsed.ids), {'weekday-index'} | {'weekday-' + row['id'] for row in report['rows']})
        self.assertEqual(parsed.hrefs.count('#weekday-index'), 30)
        self.assertEqual([link for link in parsed.hrefs if link != '#weekday-index'],
                         ['#weekday-' + photo['id']])
        self.assertTrue(all(link[1:] in parsed.ids for link in parsed.hrefs))
        photo['adjacent']['direction_sensitive'] = True
        self.assertIn('</a> — Four-week median and Prior week</li>', weekday.render(report))
        photo['median']['direction_sensitive'] = False
        photo['adjacent']['direction_sensitive'] = False
        self.assertIn('No direction-sensitive histories in this test.', weekday.render(report))
        legacy = dict(report, source=weekday.DEC06_SOURCE)
        self.assertNotIn('weekday-index', weekday.render(legacy))

    def test_dec08_rejects_bad_pin_dates_and_incomplete_cohort(self):
        raw = self.fixture()
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            weekday.extract(raw, 'dec08')
        for bad in (raw.replace(b'2026-11-04', b'2026-11-03', 1),
                    raw.replace(b'<td>1</td>', b'<td>?</td>', 1),
                    raw.replace(b'detail-en-wikipedia-23604', b'detail-en-wikipedia-9999')):
            with self.subTest(digest=sha256(bad).hexdigest()), patch.object(
                    weekday, 'DEC08_PIN', sha256(bad).hexdigest()), self.assertRaises(ValueError):
                weekday.extract(bad, 'dec08')

    def test_dec08_cli_csv(self):
        raw = self.fixture()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'fixture.html'
            path.write_bytes(raw)
            with patch.object(weekday, 'DEC08_PIN', sha256(raw).hexdigest()):
                expected = weekday.render_csv(weekday.extract(raw, 'dec08'))
                stdout = StringIO()
                with patch('sys.argv', ['weekday', str(path), '--panel', 'dec08', '--csv']), redirect_stdout(stdout):
                    weekday.main()
                self.assertEqual(stdout.getvalue(), expected)
