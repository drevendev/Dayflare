"""Pin the actual additional cohort CSV to retained source and shared arithmetic."""
import csv
from fractions import Fraction
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools import m1_additional_replay as replay
from tools.m1_additional_signal_csv import export


class AdditionalSignalTests(unittest.TestCase):
    def test_exact_source_csv(self):
        with TemporaryDirectory() as tmp:
            a, b = Path(tmp) / 'a.csv', Path(tmp) / 'b.csv'
            first = export(a)
            self.assertEqual(first, export(b))
            self.assertEqual(a.read_bytes(), first)
            retained = replay.ROOT / 'downloads/dayflare-10-2026-11-24-weekly-signals.csv'
            self.assertEqual(first, retained.read_bytes())
            self.assertEqual(sha256(first).hexdigest(),
                             'd7c844482a5c9f4a3d65b4052e477c360bdd437207764cfa471617db2f844ab6')
            rows = list(csv.DictReader(StringIO(first.decode('utf-8'))))
            raw = replay.members()
            receipt = json.loads(raw['source-receipt.json'])
            sources = {f"{s['project']}:{s['page_id']}": s for s in receipt['sources']}
            self.assertEqual(len(rows), 10)
            self.assertEqual({r['project_page_id'] for r in rows}, set(sources))
            self.assertTrue(all(len(r) == 25 for r in rows))
            for row in rows:
                source = sources[row['project_page_id']]
                daily = json.loads(raw[source['raw_member']])['items']
                weeks = [sum(d['views'] for d in daily[i:i+7]) for i in range(0, 35, 7)]
                self.assertEqual(len(daily), 35)
                self.assertEqual([int(row[f'week{i}']) for i in range(1, 6)], weeks)
                ordered = sorted(weeks[:4])
                baseline = Fraction(ordered[1] + ordered[2], 2)
                delta, step = weeks[-1] - baseline, weeks[-1] - weeks[-2]
                self.assertEqual(Fraction(row['prior4_median']), baseline)
                self.assertEqual(Fraction(row['median_delta']), delta)
                self.assertEqual(int(row['adjacent_week_step']), step)
                self.assertEqual(int(row['opposite_nonzero_signs']), int(delta * step < 0))
                self.assertEqual(Fraction(int(row['relative_lift_numerator']),
                                          int(row['relative_lift_denominator'])), delta / baseline)
                self.assertEqual(row['observation_start'], '2026-10-21')
                self.assertEqual(row['observation_end'], '2026-11-24')
                self.assertEqual(row['retrieved_at'], replay.RETRIEVED)
                self.assertEqual(row['candidate_sha256'], replay.CANDIDATE_SHA)
                self.assertEqual(row['source_endpoint'], source['endpoint'])
                self.assertEqual(row['body_sha256'], source['body_sha256'])
                self.assertEqual(row['provenance_status'], receipt['provenance_status'])
            self.assertEqual([r['project_page_id'] for r in rows
                              if r['opposite_nonzero_signs'] == '1'], ['ru.wikipedia:36225'])
            with self.assertRaises(ValueError):
                export(a)
            self.assertEqual(a.read_bytes(), first)

    def test_bad_capsule_leaves_no_destination(self):
        with TemporaryDirectory() as tmp:
            capsule = Path(tmp) / 'bad'
            raw = replay.CAPSULE.read_bytes()
            capsule.write_bytes(raw + b'\n')
            dest = Path(tmp) / 'out.csv'
            with self.assertRaises(ValueError):
                export(dest, capsule)
            self.assertFalse(dest.exists())
