import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools import m1_additional_replay as replay


class AdditionalReplayTests(unittest.TestCase):
    def test_exact_members_and_daily_values(self):
        raw = replay.members()
        candidate = json.loads(raw['candidate.json'])
        self.assertEqual(len(candidate['series']), 10)
        for row in candidate['series']:
            source = json.loads(raw[f"raw/{row['project']}.{row['page_id']}.json"])
            self.assertEqual(len(row['daily']), 35)
            self.assertEqual([x['views'] for x in row['daily']],
                             [x['views'] for x in source['items']])
        self.assertEqual(len(raw), 13)

    def test_restore_and_refuse_overwrite(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / 'restored'
            replay.restore(dest)
            self.assertEqual({str(p.relative_to(dest)): p.read_bytes() for p in dest.rglob('*')
                              if p.is_file()}, replay.members())
            with self.assertRaises(ValueError):
                replay.restore(dest)

    def test_corrupt_and_linked_capsule_rejected(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'capsule'
            raw = replay.CAPSULE.read_bytes()
            path.write_bytes(b'A' + raw[1:])
            with self.assertRaises(ValueError):
                replay.members(path)
            path.write_bytes(raw + b'\n')
            with self.assertRaises(ValueError):
                replay.members(path)
            linked = Path(tmp) / 'linked'
            linked.symlink_to(replay.CAPSULE)
            with self.assertRaises(ValueError):
                replay.members(linked)

    def test_canonical_renderer_deterministic(self):
        with TemporaryDirectory() as tmp:
            a, b = Path(tmp) / 'a', Path(tmp) / 'b'
            for dest in (a, b):
                replay.replay(dest)
            html = (a / 'index.html').read_bytes()
            self.assertEqual(html, (b / 'index.html').read_bytes())
            manifest_bytes = (a / 'preview-manifest.json').read_bytes()
            self.assertEqual(manifest_bytes, (b / 'preview-manifest.json').read_bytes())
            # #367, run 46175597369 / job 141073420961: independently
            # browser-accepted rebuilt HTML and manifest (not the older archive).
            # Intentional renderer changes require separately reviewed new pins.
            expected = {
                'candidate_sha256': replay.CANDIDATE_SHA,
                'dataset_id': 'run-20261127-172031-d3fad61ef128',
                'html_sha256': '7ec50e81514b4a9ea7e8331cb56f000521faca5af35cc495313439c9a5f0081b',
                'observation_end': '2026-11-24',
                'provenance_status': 'runtime_reported_transport_not_independently_authenticated',
                'publication_status': 'LOCAL_PREVIEW_NOT_PUBLISHED',
                'retrieved_at': '2026-11-27T17:20:31Z',
                'schema_version': 'dayflare.local-rolling-preview.v1',
                'series': 10,
                'source_seed_sha256': replay.SEED_SHA,
            }
            self.assertEqual(replay.digest(html), expected['html_sha256'])
            self.assertEqual(json.loads(manifest_bytes), expected)
            from tools.rolling_window_gate import canonical
            self.assertEqual(manifest_bytes, canonical(expected))
