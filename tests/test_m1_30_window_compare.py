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
