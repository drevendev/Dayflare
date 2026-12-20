"""Synthetic comparison logic controls; these are not provider observations."""
import csv
from datetime import date, timedelta
from io import StringIO
import unittest

from tools.m1_30_window_compare import render_comparison


def fixture(offset):
    start = date(2026, 10, 18) + timedelta(days=offset)
    dates = [(start + timedelta(days=i)).isoformat() for i in range(35)]
    series = []
    sources = []
    for n in range(1, 31):
        project = 'en.wikipedia' if n % 2 else 'ru.wikipedia'
        series.append(dict(project=project, page_id=n, title='=Example' if n == 1 else 'Example',
                           access='all-access', agent='user',
                           daily=[dict(date=d, views=n + (i + offset) // 7) for i, d in enumerate(dates)]))
        sources.append(dict(project=project, page_id=n, subject='Culture'))
    return (dict(series=series, method_version='test.v1', provider_lag_days=2, dataset_id=f'test-{offset}'),
            dict(sources=sources, observation_start=dates[0], observation_end=dates[-1],
                 retrieved_at='synthetic', candidate_sha256='a'*64,
                 provenance_status='synthetic_injected_not_upstream_evidence'))


class WindowCompareTests(unittest.TestCase):
    def compare(self, a, b):
        return render_comparison(a, b, '1'*64, '2'*64)

    def test_exact_overlap_and_deterministic_order(self):
        a, b = fixture(0), fixture(17)
        result = self.compare(a, b)
        rows = list(csv.DictReader(StringIO(result.decode())))
        self.assertEqual(len(rows), 30)
        self.assertEqual({r['overlap_days'] for r in rows}, {'18'})
        self.assertEqual({r['overlap_start'] for r in rows}, {'2026-11-04'})
        self.assertEqual({r['overlap_end'] for r in rows}, {'2026-11-21'})
        r = rows[0]
        self.assertEqual(r['project_page_id'], 'en.wikipedia:1')
        self.assertEqual(r['title'], "'=Example")
        self.assertEqual(r['overlap_requests'], str(sum(1 + i//7 for i in range(17,35))))
        self.assertEqual((r['earlier_last_week'], r['later_last_week']), ('35', '52'))
        self.assertEqual((r['earlier_median_delta'], r['later_median_delta']), ('17.5', '17.5'))
        self.assertEqual((r['earlier_previous_week_delta'], r['later_previous_week_delta']), ('7', '7'))
        self.assertEqual(r['median_sign_changed'], '0')
        self.assertEqual(r['earlier_original_sha256'], '1'*64)
        self.assertEqual(r['provenance_status'], 'synthetic_injected_not_upstream_evidence')
        b[0]['series'].reverse()
        b[1]['sources'].reverse()
        self.assertEqual(self.compare(a,b), result)

    def test_offline_reader_grouping_and_escaping(self):
        from tools.m1_30_window_reader import render_html
        from html.parser import HTMLParser
        from hashlib import sha256

        a, b = fixture(0), fixture(17)
        for candidate, _ in (a, b):
            candidate['series'][1]['title'] = '<script>alert(1)</script>'
        raw = self.compare(a, b)
        html = render_html(raw).decode('utf-8')
        self.assertEqual(html.encode('utf-8'), render_html(raw))
        self.assertIn('Synthetic or unverified comparison', html)
        self.assertIn('540 identical shared title-days', html)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', html)
        self.assertNotIn('<script>', html)
        self.assertIn(sha256(raw).hexdigest(), html)
        self.assertEqual(html.count('<article>'), 30)
        self.assertEqual(html.count('<th scope="row">'), 90)
        self.assertIn('No matching histories.', html)

        class Anchors(HTMLParser):
            def __init__(self):
                super().__init__()
                self.ids, self.links = [], []
            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if 'id' in attrs:
                    self.ids.append(attrs['id'])
                if tag == 'a' and attrs.get('href', '').startswith('#'):
                    self.links.append(attrs['href'][1:])
        parser = Anchors()
        parser.feed(html)
        self.assertEqual(len(parser.ids), len(set(parser.ids)))
        self.assertTrue(set(parser.links) <= set(parser.ids))
        self.assertEqual(len(parser.links), 8)
        with self.assertRaisesRegex(ValueError, '30 unique'):
            render_html(raw.splitlines(keepends=True)[0])

    def test_reject_incompatible_windows_and_identity(self):
        for change, message in (
            (lambda b: b[0].update(method_version='v2'), 'method'),
            (lambda b: b[1].update(provenance_status='unknown'), 'provenance'),
            (lambda b: b[0].update(provider_lag_days=3), 'lag'),
            (lambda b: b[0]['series'][0].update(title='Renamed'), 'title'),
            (lambda b: b[0]['series'][0]['daily'][0].update(views=999), 'overlap mismatch'),
            (lambda b: b[0]['series'][0]['daily'].pop(), 'incomplete'),
            (lambda b: b[0]['series'][0].update(page_id=31), 'identity'),
            (lambda b: b[0]['series'][0].update(agent='spider'), 'filters'),
        ):
            with self.subTest(message=message):
                b = fixture(17)
                change(b)
                with self.assertRaisesRegex(ValueError, message):
                    self.compare(fixture(0), b)
        with self.assertRaisesRegex(ValueError, 'precede'):
            self.compare(fixture(0), fixture(0))
        with self.assertRaisesRegex(ValueError, 'overlap'):
            self.compare(fixture(0), fixture(35))


class WindowSourceIntegrationTests(unittest.TestCase):
    def test_verified_originals_fail_closed_on_identical_window_and_bad_pin(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from zipfile import ZipFile, ZIP_DEFLATED
        from tools.m1_30_source_capsule import unpack, digest
        from tools.m1_30_window_compare import export
        capsule = Path(__file__).resolve().parents[1] / 'evidence/m1-30-20261124-source.xz.b64'
        members = unpack(capsule, '10d7fa4ed4b7c2bdab98d3c7d4c64a70d12b27aa15df5d4fd67f16194b93c543',
                         '1721869d687dd5f1b08b9ba9dcd963f8477299151f7f1c5f24090222c14fc305')
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, out = root / 'reconstructed.zip', root / 'comparison.csv'
            with ZipFile(source, 'w', ZIP_DEFLATED) as z:
                for name, value in sorted(members.items()):
                    z.writestr('m1-30-source/' + name, value)
            pin = digest(source.read_bytes())
            with self.assertRaisesRegex(ValueError, 'precede'):
                export(source, source, out, pin, pin)
            self.assertFalse(out.exists())
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                export(source, source, out, pin, '0'*64)
            self.assertFalse(out.exists())


    def test_two_distinct_verified_zip_windows_cli_and_no_replace(self):
        """Simulated transport only: exercise the positive CLI, not upstream origin."""
        from datetime import datetime, timezone
        from pathlib import Path
        import subprocess
        import sys
        from tempfile import TemporaryDirectory
        from zipfile import ZipFile, ZIP_DEFLATED
        from tools.rolling_pageview_source import FetchResult, build, canonical, endpoint, sha
        from tools.m1_30_source_capsule import digest

        origin = date(2026, 10, 18)
        pages = [dict(project='en.wikipedia' if n % 2 else 'ru.wikipedia',
                      page_id=n, title=f'Synthetic_{n}', subject='science')
                 for n in range(1, 31)]
        seed = dict(schema_version='dayflare.rolling-pageview-seeds.v1',
                    selected_at='2026-10-17', method_version='test.v1',
                    provider_lag_days=2, pages=pages)

        def count(n, i):
            if n != 1:
                return 50 + n
            if 28 <= i <= 34:
                return 200
            if i >= 45:
                return 10
            return 100

        def archive(path, offset):
            start = origin + timedelta(days=offset)
            end = start + timedelta(days=34)
            now = datetime.combine(end + timedelta(days=3), datetime.min.time(),
                                   tzinfo=timezone.utc)
            responses = {}
            for page in pages:
                raw = canonical({'items': [
                    dict(project=page['project'], article=page['title'],
                         access='all-access', agent='user', granularity='daily',
                         timestamp=(start + timedelta(days=i)).strftime('%Y%m%d00'),
                         views=count(page['page_id'], offset + i))
                    for i in range(35)]})
                responses[endpoint(page['project'], page['title'], start, end)] = (
                    FetchResult(200, raw, len(raw), sha(raw), 'identity'))

            # As in the rolling-source positive staging tests, simulate the
            # non-injected receipt path in temporary fixtures only. The results
            # are fictional and must never be treated as acquisition evidence.
            candidate, receipt, bodies = build(
                seed, fetch=responses.__getitem__, now=lambda: now,
                sleep=lambda _: None, injected=False)
            with ZipFile(path, 'w', ZIP_DEFLATED) as z:
                for name, value in (
                    ('candidate.json', canonical(candidate)),
                    ('seeds.json', canonical(seed)),
                    ('source-receipt.json', canonical(receipt)),
                    *((f'raw/{name}', value) for name, value in bodies.items()),
                ):
                    z.writestr('m1-30-source/' + name, value)
            return digest(path.read_bytes())

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            earlier, later = root / 'synthetic-a.zip', root / 'synthetic-b.zip'
            ap, bp = archive(earlier, 0), archive(later, 17)
            out, again = root / 'comparison.csv', root / 'again.csv'

            def cli(destination, *extra):
                return subprocess.run(
                    [sys.executable, '-m', 'tools.m1_30_window_compare',
                     str(earlier), str(later), str(destination),
                     '--earlier-sha256', ap, '--later-sha256', bp, *extra],
                    cwd=Path(__file__).resolve().parents[1],
                    capture_output=True, timeout=30)

            for destination in (out, again):
                result = cli(destination)
                self.assertEqual(result.returncode, 0, result.stderr.decode())
            first = out.read_bytes()
            self.assertEqual(first, again.read_bytes())
            rows = list(csv.DictReader(StringIO(first.decode('utf-8'), newline='')))
            self.assertEqual(len(rows), 30)
            self.assertTrue(all(len(row) == 31 for row in rows))
            self.assertEqual({row['overlap_days'] for row in rows}, {'18'})
            self.assertEqual({row['overlap_start'] for row in rows}, {'2026-11-04'})
            self.assertEqual({row['overlap_end'] for row in rows}, {'2026-11-21'})
            self.assertEqual(sum(int(row['median_sign_changed']) for row in rows), 1)
            self.assertEqual(sum(int(row['previous_week_sign_changed']) for row in rows), 1)
            focus = next(row for row in rows if row['project_page_id'] == 'en.wikipedia:1')
            self.assertEqual(focus['overlap_requests'], '2500')
            self.assertEqual((focus['earlier_last_week'], focus['later_last_week']), ('1400', '70'))
            self.assertEqual((focus['earlier_median_delta'], focus['later_median_delta']), ('700', '-780'))
            self.assertEqual((focus['earlier_previous_week_delta'],
                              focus['later_previous_week_delta']), ('700', '-630'))
            self.assertEqual((focus['median_sign_changed'], focus['previous_week_sign_changed']),
                             ('1', '1'))
            self.assertEqual((focus['earlier_original_sha256'], focus['later_original_sha256']),
                             (ap, bp))
            refused = cli(out)
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn(b'FileExistsError', refused.stderr)
            self.assertEqual(out.read_bytes(), first)
            self.assertEqual((digest(earlier.read_bytes()), digest(later.read_bytes())), (ap, bp))
            html = root / 'comparison.html'
            result = cli(html, '--html')
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            from tools.m1_30_window_reader import render_html
            self.assertEqual(html.read_bytes(), render_html(first))
            self.assertIn(b'Both directions changed (1)', html.read_bytes())
            self.assertIn(b'Neither direction changed (29)', html.read_bytes())
            denied = cli(html, '--html')
            self.assertNotEqual(denied.returncode, 0)
            self.assertEqual(html.read_bytes(), render_html(first))
            self.assertEqual(out.read_bytes(), first)
            self.assertEqual(set(root.iterdir()), {earlier, later, out, again, html})
