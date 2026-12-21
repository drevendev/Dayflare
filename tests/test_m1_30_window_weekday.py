from datetime import date, timedelta
from fractions import Fraction
import unittest
import csv
from io import StringIO
from tools.m1_30_window_weekday import deltas, status, render


class WindowWeekdayTests(unittest.TestCase):
    def test_calendar_weekday_not_offset(self):
        for start in (date(2026,10,18), date(2026,11,4)):
            dates = [start+timedelta(days=i) for i in range(35)]
            counts = {d.isoformat(): 10 if i < 28 else (100 if d.weekday()==0 else 10)
                      for i,d in enumerate(dates)}
            self.assertEqual(deltas(counts), (90,90))
            self.assertEqual(deltas(counts,0), (0,0))
            self.assertEqual(deltas(counts,1), (90,90))
            self.assertEqual(deltas(dict(reversed(list(counts.items()))),0),(0,0))

    def test_half_and_zero(self):
        start = date(2026,11,4)
        counts = {(start+timedelta(days=i)).isoformat(): n for i,n in enumerate(
            [1]+[0]*6+[2]+[0]*6+[3]+[0]*6+[4]+[0]*6+[0]*7)}
        self.assertEqual(deltas(counts), (Fraction(-5,2),-4))
        self.assertEqual(status(-1,1),'opposite')
        self.assertEqual(status(0,-1),'zero_transition')
        self.assertEqual(status(0,0),'same')

    def test_bad_inputs(self):
        start = date(2026,11,4)
        counts = {(start+timedelta(days=i)).isoformat(): 0 for i in range(35)}
        for omit in (-1,7,True):
            with self.assertRaises(ValueError):
                deltas(counts,omit)
        with self.assertRaises(ValueError):
            deltas(dict(list(counts.items())[1:]))
        counts[next(iter(counts))] = -1
        with self.assertRaises(ValueError):
            deltas(counts)

    def test_render_matching_windows(self):
        def panel(start):
            counts = {(start+timedelta(days=i)).isoformat(): i+1 for i in range(35)}
            # Use date-based values so the overlapping source days agree.
            counts = {d: date.fromisoformat(d).toordinal() for d in counts}
            return {('en.wikipedia',i): (('=Synthetic', 'culture', 'all-access', 'user'), dict(counts)) for i in range(1,31)}
        a, b = panel(date(2026,10,18)), panel(date(2026,11,4))
        raw = render(a,b)
        self.assertEqual(raw, render(dict(reversed(list(a.items()))), b))
        rows = list(csv.DictReader(StringIO(raw.decode())))
        self.assertEqual(len(rows),480)
        self.assertEqual(len({(r['project_page_id'],r['omitted_utc_weekday'],r['metric']) for r in rows}),480)
        self.assertTrue(all(r['status']=='same' and r['title']=="'=Synthetic" and r['overlap_days']=='18' for r in rows))
        self.assertEqual({r['days_per_week'] for r in rows if r['omitted_utc_weekday']=='none'}, {'7'})
        self.assertEqual({r['days_per_week'] for r in rows if r['omitted_utc_weekday']!='none'}, {'6'})
        b[('en.wikipedia',1)][1]['2026-11-04'] += 1
        with self.assertRaisesRegex(ValueError,'shared days'):
            render(a,b)

    def test_retained_earlier_capsule_pin_and_members(self):
        from hashlib import sha256
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import json
        from tools.m1_30_window_weekday import EARLIER_CAPSULE, earlier_members

        capsule = Path(__file__).resolve().parents[1] / 'evidence/m1-30-20261124-source.xz.b64'
        self.assertEqual(sha256(capsule.read_bytes()).hexdigest(), EARLIER_CAPSULE)
        members = earlier_members(capsule, retained=True)
        self.assertEqual(len(members), 33)
        receipt = json.loads(members['source-receipt.json'])
        self.assertEqual((receipt['observation_start'], receipt['observation_end']),
                         ('2026-10-18', '2026-11-21'))
        self.assertEqual(sha256(members['candidate.json']).hexdigest(), receipt['candidate_sha256'])
        self.assertEqual(sha256(members['seeds.json']).hexdigest(), receipt['seed_sha256'])
        for source in receipt['sources']:
            self.assertEqual(sha256(members[source['raw_member']]).hexdigest(), source['body_sha256'])
        with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
            earlier_members(capsule)
        with TemporaryDirectory() as tmp:
            altered = Path(tmp) / 'altered.b64'
            altered.write_bytes(capsule.read_bytes() + b'\n')
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                earlier_members(altered, retained=True)


from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
from unittest.mock import patch
import unittest
from tools import m1_30_window_weekday as weekday


class ComparisonOutputTests(unittest.TestCase):
    def test_comparison_only_and_default_share_validation_and_no_replace(self):
        from tools import m1_30_source_capsule as capsule, m1_30_signal_csv as signal
        from tools import m1_30_window_compare as compare

        raw = b'synthetic comparison\r\n'
        diagnostic = b'synthetic diagnostic\r\n'
        a, b = ('earlier candidate', 'earlier receipt'), ('later candidate', 'later receipt')
        with TemporaryDirectory() as tmp, \
             patch.object(weekday, 'earlier_members', return_value='earlier members') as earlier, \
             patch.object(capsule, 'extract_source_members', return_value='later members') as later, \
             patch.object(signal, '_load_verified_members', side_effect=[a, b]*4) as verify, \
             patch.object(compare, 'render_comparison', return_value=raw) as comparison, \
             patch.object(compare, '_index', return_value=(None, {})) as index, \
             patch.object(weekday, 'render', return_value=diagnostic) as render, \
             patch.object(weekday, 'COMPARISON', sha256(raw).hexdigest()):
            target = Path(tmp) / 'comparison.csv'
            args = ['earlier.b64', 'later.zip', str(target), '--earlier-capsule']
            weekday.main(args + ['--comparison-only'])
            self.assertEqual(target.read_bytes(), raw)
            earlier.assert_called_once_with(Path('earlier.b64'), retained=True)
            later.assert_called_once_with(Path('later.zip'), weekday.LATER)
            comparison.assert_called_once_with(a, b, weekday.EARLIER, weekday.LATER)
            self.assertEqual([c.args for c in verify.call_args_list], [('earlier members',), ('later members',)])
            index.assert_not_called()
            render.assert_not_called()
            with self.assertRaises(FileExistsError):
                weekday.main(args + ['--comparison-only'])
            self.assertEqual(target.read_bytes(), raw)
            target2 = Path(tmp) / 'weekday.csv'
            weekday.main(['earlier.zip', 'later.zip', str(target2)])
            earlier.assert_called_with(Path('earlier.zip'), retained=False)
            self.assertEqual(target2.read_bytes(), diagnostic)
            self.assertEqual(index.call_count, 2)
            render.assert_called_once_with({}, {})
            comparison.return_value = b'changed comparison'
            target3 = Path(tmp) / 'bad.csv'
            with self.assertRaisesRegex(ValueError, 'comparison SHA-256 mismatch'):
                weekday.main(['earlier.zip', 'later.zip', str(target3), '--comparison-only'])
            self.assertFalse(target3.exists())
            self.assertEqual(set(Path(tmp).iterdir()), {target, target2})

    def test_comparison_only_rejects_source_validation_failure(self):
        from tools import m1_30_source_capsule as capsule, m1_30_signal_csv as signal
        from tools import m1_30_window_compare as compare
        with TemporaryDirectory() as tmp, \
             patch.object(weekday, 'earlier_members', return_value={}), \
             patch.object(capsule, 'extract_source_members', return_value={}), \
             patch.object(signal, '_load_verified_members', side_effect=[({}, {}), ValueError('bad source')]), \
             patch.object(compare, 'render_comparison') as comparison:
            target = Path(tmp) / 'bad.csv'
            with self.assertRaisesRegex(ValueError, 'bad source'):
                weekday.main(['earlier.zip', 'later.zip', str(target), '--comparison-only'])
            comparison.assert_not_called()
            self.assertFalse(target.exists())


class LaterCapsuleTests(unittest.TestCase):
    def test_exact_pins_and_explicit_transport(self):
        from tools import m1_30_source_capsule as capsule
        with patch.object(capsule, 'unpack', return_value={'source': b'bytes'}) as unpack, \
             patch.object(capsule, 'extract_source_members', return_value={'source': b'bytes'}) as extract:
            source = Path('dec08')
            self.assertEqual(weekday.later_members(source), weekday.later_members(source, retained=True))
            extract.assert_called_once_with(source, weekday.LATER)
            unpack.assert_called_once_with(source, weekday.LATER_CAPSULE, weekday.LATER)
        with TemporaryDirectory() as tmp:
            bad = Path(tmp) / 'bad.b64'
            bad.write_bytes(b'wrong capsule\n')
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                weekday.later_members(bad, retained=True)

    def test_both_capsules_use_existing_comparison_gate(self):
        from tools import m1_30_signal_csv as signal
        from tools import m1_30_window_compare as compare
        raw = b'synthetic comparison\r\n'
        with TemporaryDirectory() as tmp, \
             patch.object(weekday, 'earlier_members', return_value='earlier') as earlier, \
             patch.object(weekday, 'later_members', return_value='later') as later, \
             patch.object(signal, '_load_verified_members', side_effect=[('a', 'r'), ('b', 'r')]*2) as verify, \
             patch.object(compare, 'render_comparison', return_value=raw) as comparison, \
             patch.object(weekday, 'COMPARISON', sha256(raw).hexdigest()):
            target = Path(tmp) / 'comparison.csv'
            args = ['earlier.b64', 'later.b64', str(target), '--earlier-capsule', '--later-capsule', '--comparison-only']
            weekday.main(args)
            self.assertEqual(target.read_bytes(), raw)
            earlier.assert_called_once_with(Path('earlier.b64'), retained=True)
            later.assert_called_once_with(Path('later.b64'), retained=True)
            self.assertEqual([c.args for c in verify.call_args_list], [('earlier',), ('later',)])
            comparison.assert_called_once_with(('a', 'r'), ('b', 'r'), weekday.EARLIER, weekday.LATER)
            comparison.return_value = b'changed'
            with self.assertRaisesRegex(ValueError, 'comparison SHA-256 mismatch'):
                weekday.main(args)
            self.assertEqual(target.read_bytes(), raw)


class ComparisonHtmlTests(unittest.TestCase):
    def test_pinned_html_only_after_source_and_csv_checks(self):
        from tools import m1_30_signal_csv as signal
        from tools import m1_30_window_compare as compare
        from tools import m1_30_window_reader as reader
        raw, html = b'synthetic comparison', b'<html>synthetic reader</html>'
        with TemporaryDirectory() as tmp, \
             patch.object(weekday, 'earlier_members', return_value='earlier') as earlier, \
             patch.object(weekday, 'later_members', return_value='later') as later, \
             patch.object(signal, '_load_verified_members', return_value=('candidate', 'receipt')) as verify, \
             patch.object(compare, 'render_comparison', return_value=raw) as comparison, \
             patch.object(reader, 'render_html', return_value=html) as render_html, \
             patch.object(weekday, 'render') as diagnostic, \
             patch.object(weekday, 'COMPARISON', sha256(raw).hexdigest()), \
             patch.object(weekday, 'COMPARISON_HTML', sha256(html).hexdigest()):
            target = Path(tmp) / 'comparison.html'
            args = ['earlier.b64', 'later.b64', str(target), '--earlier-capsule',
                    '--later-capsule', '--comparison-html']
            weekday.main(args)
            self.assertEqual(target.read_bytes(), html)
            earlier.assert_called_once_with(Path('earlier.b64'), retained=True)
            later.assert_called_once_with(Path('later.b64'), retained=True)
            self.assertEqual([c.args for c in verify.call_args_list],
                             [('earlier',), ('later',)])
            render_html.assert_called_once_with(raw)
            diagnostic.assert_not_called()
            with self.assertRaises(FileExistsError):
                weekday.main(args)
            self.assertEqual(target.read_bytes(), html)
            bad = Path(tmp) / 'bad.html'
            bad_args = [*args[:2], str(bad), *args[3:]]
            comparison.return_value = b'changed CSV'
            render_html.reset_mock()
            with self.assertRaisesRegex(ValueError, 'comparison SHA-256 mismatch'):
                weekday.main(bad_args)
            render_html.assert_not_called()
            comparison.return_value = raw
            render_html.return_value = b'changed HTML'
            with self.assertRaisesRegex(ValueError, 'comparison HTML SHA-256 mismatch'):
                weekday.main(bad_args)
            with self.assertRaises(SystemExit):
                weekday.main(bad_args + ['--comparison-only'])
            self.assertEqual(set(Path(tmp).iterdir()), {target})
            self.assertEqual(target.read_bytes(), html)
