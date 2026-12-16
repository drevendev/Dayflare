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
