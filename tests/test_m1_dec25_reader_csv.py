import csv
from datetime import timedelta
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import m1_dec25_reader_csv as m


def fixture():
    parts = []
    for edition, page in sorted(m.IDS):
        lang = edition[:2]
        key = f'detail-{lang}-wikipedia-{page}'
        parts.append(f'<div class="card" data-series="{key}" data-title="A &amp; Б" data-page-id="{page}" data-edition="{edition}" data-subject="books">')
        for i in range(35):
            d = (m.START + timedelta(days=i)).isoformat()
            parts.append(f'<tr id="day-{key}-{d}"><th scope="row">{d}</th><td>{i:,}</td></tr>')
    return '\n'.join(parts)


class ReaderCSVTests(unittest.TestCase):
    def test_complete_zero_and_utf8_title(self):
        rows = list(m._rows(fixture()))
        self.assertEqual(len(rows), 700)
        self.assertEqual(len({(r[0], r[1], r[4]) for r in rows}), 700)
        self.assertEqual(rows[0][2], 'A & Б')
        self.assertEqual(rows[0][5], 0)
        self.assertEqual(rows[34][4], '2026-12-25')

    def test_missing_and_duplicate_date(self):
        text = fixture()
        first = next(line for line in text.splitlines() if line.startswith('<tr'))
        for changed in (text.replace(first, '', 1), text.replace(first, first + '\n' + first, 1)):
            with self.assertRaises(ValueError):
                list(m._rows(changed))

    def test_wrong_card_and_bad_count(self):
        text = fixture()
        for changed in (text.replace('data-page-id="3921"', 'data-page-id="1"', 1),
                        text.replace('<td>0</td>', '<td>00</td>', 1)):
            with self.assertRaises(ValueError):
                list(m._rows(changed))

    def test_wrong_pin_and_create_only(self):
        with tempfile.TemporaryDirectory() as d:
            source, out = Path(d)/'source.html', Path(d)/'out.csv'
            source.write_bytes(b'wrong')
            with self.assertRaises(ValueError):
                m.export(source, out)
            self.assertFalse(out.exists())
            with patch.object(m, 'render', return_value=b'a,b\r\n1,2\r\n'):
                m.export(source, out)
                with self.assertRaises(FileExistsError):
                    m.export(source, out)
            self.assertEqual(out.read_bytes(), b'a,b\r\n1,2\r\n')
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ['out.csv', 'source.html'])

    def test_failed_link_leaves_no_output(self):
        with tempfile.TemporaryDirectory() as d:
            source, out = Path(d)/'source.html', Path(d)/'out.csv'
            source.write_bytes(b'fixture')
            with patch.object(m, 'render', return_value=b'complete'), patch.object(m.os, 'link', side_effect=OSError('link failed')):
                with self.assertRaises(OSError):
                    m.export(source, out)
            self.assertEqual(list(Path(d).iterdir()), [source])

    def test_render_crlf_and_roundtrip(self):
        raw = fixture().encode('utf-8')
        with patch.object(m, 'PIN', m.sha256(raw).hexdigest()):
            data = m.render(raw)
            self.assertEqual(m.render(raw), data)
            self.assertEqual(data.count(b'\r\n'), 701)
            rows = list(csv.DictReader(StringIO(data.decode('utf-8'), newline='')))
            self.assertEqual(len(rows), 700)
            self.assertEqual(rows[0]['title'], 'A & Б')
            self.assertEqual(rows[0]['requests'], '0')


if __name__ == '__main__':
    unittest.main()
