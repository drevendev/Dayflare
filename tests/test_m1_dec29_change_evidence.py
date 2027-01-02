"""Synthetic integration controls; real Dec29 acceptance is a separate replay."""
import base64
import csv
from io import StringIO
from datetime import timedelta
from hashlib import sha256
from html import escape
from fractions import Fraction
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import m1_dec29_change_evidence as m
from tools import m1_dec25_reader_csv as daily


def fixture():
    parts = []
    for edition, page in sorted(daily.IDS):
        key = f'detail-{edition[:2]}-wikipedia-{page}'
        parts.append(f'<div class="card" data-series="{key}" data-title="A &amp; Б" data-page-id="{page}" data-edition="{edition}" data-subject="books">')
        for i in range(35):
            d = (daily.DEC29_START + timedelta(days=i)).isoformat()
            parts.append(f'<tr id="day-{key}-{d}"><th scope="row">{d}</th><td>{i}</td></tr>')
    return '\n'.join(parts).encode('utf-8')


class ChangeEvidenceTests(unittest.TestCase):
    def test_exact_coverage_and_decomposition(self):
        raw = fixture()
        with patch.object(daily, 'DEC29_PIN', sha256(raw).hexdigest()):
            rows = m.collect(raw)
            self.assertEqual(len(rows), 20)
            self.assertEqual(len({r['id'] for r in rows}), 20)
            for r in rows:
                self.assertEqual(r['weeks'], [21, 70, 119, 168, 217])
                self.assertEqual(r['median'], 122.5)
                self.assertEqual(r['step'], 49)
                self.assertEqual(sum(r['values'][28+i]-r['values'][21+i] for i in range(7)), r['step'])
            html = m.build(raw)
            self.assertEqual(html, m.build(raw))
            self.assertEqual(html.count(b'<details id='), 20)
            self.assertEqual(html.count(b'<caption>'), 61)
            self.assertEqual(html.count(b'<details class="daily-history">'), 20)
            self.assertEqual(html.count(b'<caption>Daily requests across five UTC weeks</caption>'), 20)
            for i in range(35):
                d = (daily.DEC29_START + timedelta(days=i)).isoformat()
                self.assertEqual(html.count(f'<tr><th scope="row">{d}</th><td>{i}</td></tr>'.encode()), 20)
            self.assertEqual(html.count(b'<table class="overview">'), 1)
            for row in rows:
                self.assertEqual(html.count(f'href="#{row["id"]}-evidence"'.encode()), 1)
                self.assertEqual(html.count(f'<details id="{row["id"]}"'.encode()), 1)
                self.assertEqual(html.count(f'<h3 id="{row["id"]}-evidence" tabindex="-1">'.encode()), 1)
            self.assertIn(b'<h2 id="evidence-index" tabindex="-1">', html)
            self.assertIn(b'href="#history-list"', html)
            self.assertIn(b'<h2 id="history-list" tabindex="-1">', html)
            self.assertEqual(html.count(b'<small>No flags in tested cases</small>'), 20)
            self.assertEqual(html.count(b'Back to history overview'), 20)
            self.assertIn('A &amp; Б'.encode(), html)
            self.assertIn(b'0 of 20 histories have diagnostic flags', html)

    def test_daily_history_zero_and_large_counts(self):
        values = [0] * 34 + [123456]
        def day(i):
            return (daily.DEC29_START + timedelta(days=i)).isoformat()
        html = m.daily_history(values, day)
        self.assertIn('<details class="daily-history">', html)
        self.assertNotIn('<details open', html)
        self.assertEqual(html.count('<td>0</td>'), 34)
        self.assertIn('<tr><th scope="row">2026-12-29</th><td>123,456</td></tr>', html)
        self.assertEqual(html.count('<th scope="row">'), 35)
        self.assertEqual(html, m.daily_history(values, day))

    def test_overview_exact_values_and_flags(self):
        rows = [dict(id='detail-en-wikipedia-1', title='A & <B>', weeks=[1234],
                     median=Fraction(-1, 2), step=2, flags=['test']),
                dict(id='detail-ru-wikipedia-1', title='Б', weeks=[0],
                     median=0, step=0, flags=[])]
        html = m.overview(rows, lambda r: escape(r['title']))
        self.assertIn('href="#detail-en-wikipedia-1-evidence">A &amp; &lt;B&gt;</a><small>1 flag</small>', html)
        self.assertIn('<td>1,234</td><td>-1/2</td><td>+2</td>', html)
        self.assertIn('<td>0</td><td>0</td><td>0</td>', html)
        self.assertIn('No flags in tested cases', html)
        self.assertEqual(html.count('scope="row"'), 2)
        self.assertEqual(html.count('scope="col"'), 4)
        self.assertLess(html.index('detail-en-wikipedia-1'), html.index('detail-ru-wikipedia-1'))

    def test_reject_wrong_pin_and_missing_day(self):
        raw = fixture()
        with self.assertRaises(ValueError):
            m.build(raw)
        damaged = b'\n'.join(raw.splitlines()[1:])
        with patch.object(daily, 'DEC29_PIN', sha256(damaged).hexdigest()):
            with self.assertRaises(ValueError):
                m.build(damaged)

    def test_summary_csv_exact_and_deterministic(self):
        raw = fixture()
        with patch.object(daily, 'DEC29_PIN', sha256(raw).hexdigest()):
            output = m.build(raw, summary_csv=True)
            self.assertEqual(output, m.build(raw, summary_csv=True))
            html = m.build(raw)
            self.assertEqual(html, m.render(m.collect(raw)).encode('utf-8'))
            prefix = b'href="data:text/csv;charset=utf-8;base64,'
            self.assertEqual(html.count(prefix), 1)
            payload = html.split(prefix, 1)[1].split(b'"', 1)[0]
            self.assertEqual(base64.b64decode(payload, validate=True), output)
            self.assertIn(b'download="dayflare-dec29-summary.csv"', html)
            rows = list(csv.DictReader(StringIO(output.decode('utf-8'), newline='')))
            self.assertEqual(len(rows), 20)
            self.assertEqual({r['history_id'] for r in rows}, {r['id'] for r in m.collect(raw)})
            for r in rows:
                self.assertEqual(r['title'], 'A & Б')
                self.assertEqual([int(r[f'week{i}_requests']) for i in range(1, 6)],
                                 [21, 70, 119, 168, 217])
                self.assertEqual((r['median_delta_numerator'], r['median_delta_denominator']),
                                 ('245', '2'))
                self.assertEqual(r['prior_week_delta_requests'], '49')
                self.assertEqual((r['diagnostic_flag_count'], r['diagnostic_flags']), ('0', ''))
                self.assertEqual(r['source_html_sha256'], daily.DEC29_PIN)
                self.assertEqual(r['source_status'], 'staged_unpublished_reader')
                self.assertEqual((r['observation_start_utc'], r['observation_end_utc']),
                                 ('2026-11-25', '2026-12-29'))
                self.assertIn(r['edition'], ('en.wikipedia', 'ru.wikipedia'))
            damaged = b'\n'.join(raw.splitlines()[1:])
            with self.assertRaises(ValueError):
                m.build(damaged, summary_csv=True)

    def test_summary_csv_half_flag_and_create_only(self):
        row = dict(id='detail-ru-wikipedia-1', lang='ru', title='Б, "A"',
                   weeks=[0, 0, 1, 1, 0], median=Fraction(-1, 2), step=-1,
                   flags=['Weekday-sensitive median'])
        result = next(csv.DictReader(StringIO(m.render_summary_csv([row]).decode('utf-8'))))
        self.assertEqual((result['title'], result['median_delta_numerator'],
                          result['median_delta_denominator']), ('Б, "A"', '-1', '2'))
        self.assertEqual((result['diagnostic_flag_count'], result['diagnostic_flags']),
                         ('1', 'Weekday-sensitive median'))
        raw = fixture()
        with tempfile.TemporaryDirectory() as d, patch.object(daily, 'DEC29_PIN', sha256(raw).hexdigest()):
            source, out = Path(d)/'source.html', Path(d)/'summary.csv'
            source.write_bytes(raw)
            argv = [str(source), str(out), '--summary-csv']
            self.assertEqual(m.main(argv), 0)
            saved = out.read_bytes()
            self.assertEqual(saved, m.build(raw, summary_csv=True))
            with self.assertRaises(SystemExit) as exc:
                m.main(argv)
            self.assertEqual(exc.exception.code, 2)
            self.assertEqual(out.read_bytes(), saved)

    def test_cli_no_replacement(self):
        raw = fixture()
        with tempfile.TemporaryDirectory() as d, patch.object(daily, 'DEC29_PIN', sha256(raw).hexdigest()):
            source, out = Path(d)/'source.html', Path(d)/'evidence.html'
            source.write_bytes(raw)
            self.assertEqual(m.main([str(source), str(out)]), 0)
            saved = out.read_bytes()
            with self.assertRaises(SystemExit) as exc:
                m.main([str(source), str(out)])
            self.assertEqual(exc.exception.code, 2)
            self.assertEqual(out.read_bytes(), saved)
