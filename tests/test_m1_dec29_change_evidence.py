"""Synthetic integration controls; real Dec29 acceptance is a separate replay."""
from datetime import timedelta
from hashlib import sha256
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
            self.assertEqual(html.count(b'<caption>'), 40)
            self.assertIn('A &amp; Б'.encode(), html)
            self.assertIn(b'0 of 20 histories have diagnostic flags', html)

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
