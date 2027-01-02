"""Synthetic integration controls; real Dec29 acceptance is a separate replay."""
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
