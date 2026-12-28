import csv
from contextlib import redirect_stderr
from fractions import Fraction
from io import StringIO
import json
from zipfile import ZIP_DEFLATED, ZipFile
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.m1_30_signal_csv import (
    _write_new_csv, export, export_original, main, render_csv, render_daily_csv, signals,
)
from tools.m1_30_source_capsule import canonical, digest, unpack

ROOT = Path(__file__).resolve().parents[1]
CAPSULE = ROOT / 'evidence/m1-30-20261124-source.xz.b64'
CAPSULE_PIN = '10d7fa4ed4b7c2bdab98d3c7d4c64a70d12b27aa15df5d4fd67f16194b93c543'
ORIGINAL_PIN = '1721869d687dd5f1b08b9ba9dcd963f8477299151f7f1c5f24090222c14fc305'


class SignalTests(unittest.TestCase):
    def test_distinct_signs(self):
        self.assertEqual(signals([20, 21, 22, 10, 15]),
                         (Fraction(41, 2), Fraction(-11, 2), Fraction(-11, 41), 5, True))
        self.assertFalse(signals([10, 10, 10, 5, 10])[-1])

    def test_zero_and_tiny_baseline(self):
        self.assertEqual(signals([0, 0, 0, 0, 2]), (0, 2, None, 2, False))
        self.assertEqual(signals([1, 1, 1, 1, 10])[2], 9)

    def test_invalid(self):
        for weekly in ([1]*4, [1, 2, 3, 4, True], [1, 2, 3, 4, -1]):
            with self.assertRaises(ValueError):
                signals(weekly)
        with self.assertRaises(ValueError):
            render_csv({}, {'provenance_status': 'synthetic_injected_not_upstream_evidence'})

    def test_retained_source(self):
        with TemporaryDirectory() as tmp:
            a, b = Path(tmp)/'a.csv', Path(tmp)/'b.csv'
            first = export(CAPSULE, a, CAPSULE_PIN, ORIGINAL_PIN)
            self.assertEqual(first, export(CAPSULE, b, CAPSULE_PIN, ORIGINAL_PIN))
            self.assertEqual(a.read_bytes(), first)
            expected_header = (
                'project_page_id', 'title', 'subject', 'week1', 'week2',
                'week3', 'week4', 'week5', 'prior4_median', 'median_delta',
                'relative_lift_numerator', 'relative_lift_denominator',
                'adjacent_week_step', 'opposite_nonzero_signs', 'dataset_id',
                'method_version', 'observation_start', 'observation_end',
                'retrieved_at', 'access', 'agent', 'candidate_sha256',
                'source_endpoint', 'body_sha256', 'provenance_status',
            )
            records = list(csv.reader(StringIO(first.decode('utf-8'))))
            self.assertEqual(tuple(records[0]), expected_header)
            self.assertEqual(len(records), 31)
            self.assertTrue(all(len(record) == len(expected_header) for record in records))
            self.assertIn(f"30 data rows (one per title history) and {len(expected_header)} columns",
                          (ROOT / 'README.md').read_text(encoding='utf-8'))
            self.assertIn(f"30 data rows and {len(expected_header)} columns",
                          (ROOT / 'docs/M1_30_SOURCE_CAPSULE.md').read_text(encoding='utf-8'))
            rows = list(csv.DictReader(StringIO(first.decode('utf-8'))))
            self.assertEqual(len(rows), 30)
            self.assertEqual(sum(int(r['opposite_nonzero_signs']) for r in rows), 7)
            for r in rows:
                weeks = [int(r[f'week{i}']) for i in range(1, 6)]
                base = Fraction(r['prior4_median'])
                delta = Fraction(r['median_delta'])
                self.assertEqual(delta, weeks[-1] - base)
                self.assertEqual(int(r['adjacent_week_step']), weeks[-1] - weeks[-2])
                self.assertEqual(Fraction(int(r['relative_lift_numerator']),
                                          int(r['relative_lift_denominator'])), delta / base)
            with self.assertRaises(FileExistsError):
                export(CAPSULE, a, CAPSULE_PIN, ORIGINAL_PIN)
            rejected = Path(tmp)/'bad.csv'
            with self.assertRaises(ValueError):
                export(CAPSULE, rejected, '0'*64, ORIGINAL_PIN)
            self.assertFalse(rejected.exists())

    def test_daily_export_matches_all_retained_observations(self):
        members = unpack(CAPSULE, CAPSULE_PIN, ORIGINAL_PIN)
        candidate = json.loads(members['candidate.json'])

        def order(row):
            counts = [point['views'] for point in row['daily']]
            weeks = [sum(counts[i:i + 7]) for i in range(0, 35, 7)]
            prior = sorted(weeks[:4])
            delta = Fraction(weeks[-1]) - Fraction(prior[1] + prior[2], 2)
            return (-abs(delta), row['project'], row['page_id'])

        expected = [
            [point['date'], f"{row['project']}:{row['page_id']}", str(point['views']),
             candidate['dataset_id'], candidate['method_version']]
            for row in sorted(candidate['series'], key=order)
            for point in row['daily']
        ]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / 'daily.csv'
            daily = export(CAPSULE, output, CAPSULE_PIN, ORIGINAL_PIN, daily=True)
            self.assertEqual(output.read_bytes(), daily)
            self.assertEqual(daily, export(CAPSULE, root / 'again.csv',
                                          CAPSULE_PIN, ORIGINAL_PIN, daily=True))
            rows = list(csv.reader(StringIO(daily.decode('utf-8'), newline='')))
            self.assertEqual(rows[0], ['utc_date', 'project_page_id', 'requests',
                                       'dataset_id', 'method_version'])
            self.assertEqual(len(expected), 1050)
            self.assertEqual(len({(r[0], r[1]) for r in expected}), 1050)
            self.assertEqual(rows[1:], expected)
            self.assertEqual(daily.count(b'\r\n'), 1051)

            # Reconstructed test transport of retained members, not new acquisition.
            source = root / 'reconstructed.zip'
            with ZipFile(source, 'w', ZIP_DEFLATED) as z:
                for name, value in sorted(members.items()):
                    z.writestr('m1-30-source/' + name, value)
            pin = digest(source.read_bytes())
            direct = root / 'direct.csv'
            main([str(source), str(direct), '--original-zip',
                  '--original-sha256', pin, '--daily'])
            self.assertEqual(direct.read_bytes(), daily)
            with self.assertRaises(FileExistsError):
                export_original(source, direct, pin, daily=True)
            self.assertEqual(direct.read_bytes(), daily)
            rejected = root / 'bad.csv'
            with self.assertRaises(ValueError):
                export_original(source, rejected, '0' * 64, daily=True)
            self.assertFalse(rejected.exists())

            raw_name = next(name for name in members if name.startswith('raw/'))
            bad = root / 'tampered.zip'
            with ZipFile(bad, 'w', ZIP_DEFLATED) as z:
                for name, value in sorted(members.items()):
                    z.writestr('m1-30-source/' + name,
                               value + b' ' if name == raw_name else value)
            with self.assertRaises(ValueError):
                export_original(bad, rejected, digest(bad.read_bytes()), daily=True)
            self.assertFalse(rejected.exists())

        with self.assertRaisesRegex(ValueError, 'real-source receipt required'):
            render_daily_csv(candidate, {'provenance_status': 'synthetic_injected_not_upstream_evidence'})

    def test_direct_zip_matches_retained_capsule_and_rejects_bad_source(self):
        # This is a reconstructed test transport of retained members, NOT the
        # original Actions ZIP or a new acquisition/transport receipt.
        members = unpack(CAPSULE, CAPSULE_PIN, ORIGINAL_PIN)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)

            def archive(name, contents):
                source = root / name
                with ZipFile(source, 'w', ZIP_DEFLATED) as z:
                    for member, value in sorted(contents.items()):
                        z.writestr('m1-30-source/' + member, value)
                return source, digest(source.read_bytes())

            source, pin = archive('reconstructed.zip', members)
            expected = export(CAPSULE, root / 'capsule.csv', CAPSULE_PIN, ORIGINAL_PIN)
            destination = root / 'direct.csv'
            self.assertEqual(export_original(source, destination, pin), expected)
            main([str(source), str(root / 'cli.csv'), '--original-zip',
                  '--original-sha256', pin])
            self.assertEqual((root / 'cli.csv').read_bytes(), expected)
            with self.assertRaises(FileExistsError):
                export_original(source, destination, pin)
            self.assertEqual(destination.read_bytes(), expected)
            self.assertEqual(digest(source.read_bytes()), pin)

            rejected = root / 'rejected.csv'
            with self.assertRaises(ValueError):
                export_original(source, rejected, '0' * 64)
            self.assertFalse(rejected.exists())
            raw = next(name for name in members if name.startswith('raw/'))
            bad, bad_pin = archive('tampered.zip', {**members, raw: members[raw] + b' '})
            with self.assertRaises(ValueError):
                export_original(bad, rejected, bad_pin)
            self.assertFalse(rejected.exists())

            unexpected, unexpected_pin = archive('unexpected.zip', {
                **members, 'unexpected.json': b'{}'})
            with self.assertRaisesRegex(ValueError, 'unexpected source inventory'):
                export_original(unexpected, rejected, unexpected_pin)
            self.assertFalse(rejected.exists())

            duplicate, _ = archive('duplicate.zip', members)
            with ZipFile(duplicate, 'a', ZIP_DEFLATED) as z:
                with self.assertWarns(UserWarning):
                    z.writestr('m1-30-source/' + raw, members[raw])
            with self.assertRaisesRegex(ValueError, 'duplicate ZIP entries'):
                export_original(duplicate, rejected, digest(duplicate.read_bytes()))
            self.assertFalse(rejected.exists())

            receipt = json.loads(members['source-receipt.json'])
            receipt['provenance_status'] = 'synthetic_injected_not_upstream_evidence'
            synthetic, synthetic_pin = archive('synthetic-label.zip', {
                **members, 'source-receipt.json': canonical(receipt)})
            with self.assertRaisesRegex(ValueError, 'real-source receipt required'):
                export_original(synthetic, rejected, synthetic_pin)
            self.assertFalse(rejected.exists())

    def test_cli_requires_exactly_one_source_mode(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, destination = root / 'missing.zip', root / 'out.csv'
            args = [str(source), str(destination), '--original-sha256', '0' * 64]
            for flags in ([], ['--original-zip', '--capsule-sha256', '1' * 64]):
                with self.subTest(flags=flags), redirect_stderr(StringIO()):
                    with self.assertRaises(SystemExit) as exc:
                        main(args + flags)
                    self.assertEqual(exc.exception.code, 2)
                self.assertFalse(destination.exists())


class AtomicCsvTests(unittest.TestCase):
    def test_complete_bytes_and_existing_destination(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / 'weekly.csv'
            payload = 'title,week\r\nКнига,42\r\n'.encode('utf-8')
            _write_new_csv(target, payload)
            self.assertEqual(target.read_bytes(), payload)
            with self.assertRaises(FileExistsError):
                _write_new_csv(target, b'new bytes')
            self.assertEqual(target.read_bytes(), payload)
            self.assertEqual(list(root.iterdir()), [target])

    def test_failed_flush_or_link_leaves_no_output_and_allows_retry(self):
        for operation in ('fsync', 'link'):
            with self.subTest(operation=operation), TemporaryDirectory() as tmp:
                root = Path(tmp)
                target = root / 'weekly.csv'
                with patch('tools.m1_30_signal_csv.os.' + operation,
                           side_effect=OSError('simulated filesystem failure')):
                    with self.assertRaisesRegex(OSError, 'simulated filesystem failure'):
                        _write_new_csv(target, b'complete bytes')
                self.assertEqual(list(root.iterdir()), [])
                _write_new_csv(target, b'complete bytes')
                self.assertEqual(target.read_bytes(), b'complete bytes')
                self.assertEqual(list(root.iterdir()), [target])

    def test_concurrent_destination_is_not_overwritten(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / 'weekly.csv'
            from os import link as real_link

            def concurrent_writer(source, destination):
                target.write_bytes(b'other writer')
                real_link(source, destination)

            with patch('tools.m1_30_signal_csv.os.link', side_effect=concurrent_writer):
                with self.assertRaises(FileExistsError):
                    _write_new_csv(target, b'our bytes')
            self.assertEqual(target.read_bytes(), b'other writer')
            self.assertEqual(list(root.iterdir()), [target])


class AdjacentDayTests(unittest.TestCase):
    def test_retained_source_and_exact_seven_day_steps(self):
        from tools.m1_30_adjacent_days import export as adjacent_export, main as adjacent_main, HEADER
        members = unpack(CAPSULE, CAPSULE_PIN, ORIGINAL_PIN)
        candidate = json.loads(members['candidate.json'])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / 'adjacent.csv'
            payload = adjacent_export(CAPSULE, first, ORIGINAL_PIN, capsule_pin=CAPSULE_PIN)
            self.assertEqual(payload, first.read_bytes())
            self.assertEqual(payload, adjacent_export(CAPSULE, root / 'again.csv',
                                                     ORIGINAL_PIN, capsule_pin=CAPSULE_PIN))
            records = csv.DictReader(StringIO(payload.decode('utf-8')))
            self.assertEqual(tuple(records.fieldnames), HEADER)
            rows = list(records)
            self.assertEqual(len(rows), 210)
            for i, series in enumerate(candidate['series']):
                group = rows[i * 7:i * 7 + 7]
                previous, latest = series['daily'][21:28], series['daily'][28:35]
                self.assertEqual([x['previous_date_utc'] for x in group], [x['date'] for x in previous])
                self.assertEqual([x['latest_date_utc'] for x in group], [x['date'] for x in latest])
                self.assertEqual([int(x['previous_requests']) for x in group], [x['views'] for x in previous])
                self.assertEqual([int(x['latest_requests']) for x in group], [x['views'] for x in latest])
                steps = [b['views'] - a['views'] for a, b in zip(previous, latest, strict=True)]
                self.assertEqual([int(x['daily_step']) for x in group], steps)
                self.assertEqual({int(x['weekly_step']) for x in group}, {sum(steps)})
                self.assertEqual({x['project_page_id'] for x in group},
                                 {f"{series['project']}:{series['page_id']}"})
            # Reconstructed test transport of retained members, not original ZIP.
            original = root / 'test.zip'
            with ZipFile(original, 'w', ZIP_DEFLATED) as z:
                for name, value in sorted(members.items()):
                    z.writestr('m1-30-source/' + name, value)
            direct = root / 'direct.csv'
            adjacent_main([str(original), str(direct), '--original-zip',
                           '--original-sha256', digest(original.read_bytes())])
            self.assertEqual(payload, direct.read_bytes())
            with self.assertRaises(FileExistsError):
                adjacent_export(CAPSULE, first, ORIGINAL_PIN, capsule_pin=CAPSULE_PIN)
            self.assertEqual(payload, first.read_bytes())
            rejected = root / 'rejected.csv'
            with self.assertRaises(ValueError):
                adjacent_export(CAPSULE, rejected, ORIGINAL_PIN, capsule_pin='0' * 64)
            self.assertFalse(rejected.exists())

    def test_rejects_incomplete_or_invalid_observations(self):
        from copy import deepcopy
        from tools.m1_30_adjacent_days import render
        members = unpack(CAPSULE, CAPSULE_PIN, ORIGINAL_PIN)
        candidate = json.loads(members['candidate.json'])
        receipt = json.loads(members['source-receipt.json'])
        for value in (True, -1, None):
            bad = deepcopy(candidate)
            bad['series'][0]['daily'][21]['views'] = value
            with self.assertRaises(ValueError):
                render(bad, receipt)
        bad = deepcopy(candidate)
        bad['series'][0]['daily'].pop()
        with self.assertRaises(ValueError):
            render(bad, receipt)
        bad = deepcopy(candidate)
        bad['series'][1] = bad['series'][0]
        with self.assertRaises(ValueError):
            render(bad, receipt)
        with self.assertRaises(ValueError):
            render(candidate, {**receipt, 'provenance_status': 'synthetic_injected_not_upstream_evidence'})


class AdjacentReaderTests(unittest.TestCase):
    def test_exact_capsule_reader_and_no_overwrite(self):
        from html.parser import HTMLParser
        from tools.m1_30_adjacent_view import export as export_view
        from tools.m1_30_adjacent_days import render as render_csv

        class Reader(HTMLParser):
            def __init__(self):
                super().__init__()
                self.keys, self.pairs, self.totals = [], [], []
                self.section = None
                self.in_td = False
                self.cells = []
            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == 'details':
                    self.keys.append(attrs['data-key'])
                if tag in ('tbody', 'tfoot'):
                    self.section = tag
                if tag == 'td' and self.section:
                    self.in_td = True
                    self.cells.append('')
            def handle_data(self, data):
                if self.in_td:
                    self.cells[-1] += data
            def handle_endtag(self, tag):
                if tag == 'td':
                    self.in_td = False
                if tag == 'tr' and self.section:
                    values = tuple(int(v.replace(',', '')) for v in self.cells)
                    (self.pairs if self.section == 'tbody' else self.totals).append(values)
                    self.cells = []
                if tag in ('tbody', 'tfoot'):
                    self.section = None

        members = unpack(CAPSULE, CAPSULE_PIN, ORIGINAL_PIN)
        candidate = json.loads(members['candidate.json'])
        receipt = json.loads(members['source-receipt.json'])
        rows = list(csv.DictReader(StringIO(render_csv(candidate, receipt).decode())))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / 'reader.html'
            result = export_view(CAPSULE, target, ORIGINAL_PIN, capsule_pin=CAPSULE_PIN)
            self.assertEqual(result, target.read_bytes())
            self.assertEqual(result, export_view(CAPSULE, root / 'again.html',
                                                 ORIGINAL_PIN, capsule_pin=CAPSULE_PIN))
            reader = Reader()
            reader.feed(result.decode())
            self.assertEqual(reader.keys, list(dict.fromkeys(r['project_page_id'] for r in rows)))
            self.assertEqual(len(reader.keys), 30)
            self.assertEqual(reader.pairs, [tuple(int(r[k]) for k in
                             ('previous_requests', 'latest_requests', 'daily_step')) for r in rows])
            self.assertEqual(reader.totals, [tuple(sum(p[j] for p in reader.pairs[i:i+7])
                             for j in range(3)) for i in range(0, 210, 7)])
            self.assertIn(b'Offline candidate', result)
            self.assertIn(b'id="controls" class="controls" hidden', result)
            self.assertIn(b'id="histories" tabindex="-1"', result)
            self.assertIn(b'role="status"', result)
            with self.assertRaises(FileExistsError):
                export_view(CAPSULE, target, ORIGINAL_PIN, capsule_pin=CAPSULE_PIN)
            self.assertEqual(target.read_bytes(), result)
            with self.assertRaises(ValueError):
                export_view(CAPSULE, root / 'invalid.html', ORIGINAL_PIN, capsule_pin='0'*64)
            self.assertFalse((root / 'invalid.html').exists())

    def test_invalid_and_escaped_input(self):
        from tools.m1_30_adjacent_view import render_html
        members = unpack(CAPSULE, CAPSULE_PIN, ORIGINAL_PIN)
        candidate = json.loads(members['candidate.json'])
        receipt = json.loads(members['source-receipt.json'])
        candidate['series'][0]['title'] = '<b>test & escape</b>'
        result = render_html(candidate, receipt)
        self.assertIn(b'&lt;b&gt;test &amp; escape&lt;/b&gt;', result)
        self.assertNotIn(b'<b>test & escape</b>', result)
        candidate['series'][0]['daily'][21]['views'] = True
        with self.assertRaises(ValueError):
            render_html(candidate, receipt)
