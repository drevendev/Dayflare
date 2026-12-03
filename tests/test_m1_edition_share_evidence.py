"""Synthetic transport controls for the fixed four-request evidence job."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from tools import m1_edition_share as share
from tools import m1_edition_share_evidence as evidence
from tools import rolling_pageview_source as transport


class EditionShareEvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.reader = Path(tmp.name) / 'atlas.html'
        self.out = Path(tmp.name) / 'result'
        raw = ''.join(f'<tr id="day-detail-{ed}-wikipedia-{pid}-{d}"><th scope="row">{d}</th><td>10</td></tr>'
                      for ed, (pid, _) in share.PAIR.items() for d in share.DAYS).encode()
        self.reader.write_bytes(raw)
        pin = patch.object(share, 'PIN', sha256(raw).hexdigest())
        pin.start()
        self.addCleanup(pin.stop)
        self.responses = []
        for ed, (_, title) in share.PAIR.items():
            for article in (False, True):
                rows = [{'project': ed + '.wikipedia', 'access': 'all-access', 'agent': 'user',
                         'granularity': 'daily', 'timestamp': d.replace('-', '') + '00',
                         'views': 10 if article else 1000} for d in share.DAYS]
                if article:
                    for row in rows:
                        row['article'] = title.replace(' ', '_')
                body = json.dumps({'items': rows}).encode()
                self.responses.append(transport.FetchResult(200, body, len(body), sha256(body).hexdigest(), 'identity'))

    def test_exact_four_paced_requests_and_replay(self):
        fetch, pause = Mock(side_effect=self.responses), Mock()
        def cli(command, **kwargs):
            root = Path(command[3]).parent
            report = share.compare(share.extract((root / 'atlas.html').read_bytes()),
                {ed: (root / f'{ed}-aggregate.json').read_bytes() for ed in share.PAIR})
            return share.render(report).encode() if '--html' in command else json.dumps(report).encode()
        with patch.object(evidence.subprocess, 'check_output', side_effect=cli) as replay:
            receipt = evidence.collect(self.reader, self.out, fetch=fetch, pause=pause)
        self.assertEqual(fetch.call_count, 4)
        self.assertEqual(pause.call_count, 3)
        self.assertEqual(replay.call_count, 4)
        self.assertEqual(receipt['title_days_matched'], 70)
        self.assertEqual(receipt['aggregate_days_validated'], 70)
        for source in receipt['sources']:
            self.assertEqual(source['body_sha256'], sha256((self.out / source['file']).read_bytes()).hexdigest())
        self.assertEqual(set(p.name for p in self.out.iterdir()), {'atlas.html', 'en-title.json',
            'ru-title.json', 'en-aggregate.json', 'ru-aggregate.json', 'report.html', 'report.json', 'receipt.json'})

    def test_bad_pin_precedes_network(self):
        self.reader.write_bytes(b'changed')
        fetch = Mock()
        with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
            evidence.collect(self.reader, self.out, fetch=fetch)
        fetch.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_changed_title_stops_without_output_or_retry(self):
        response = self.responses[1]
        doc = json.loads(response.body)
        doc['items'][0]['views'] += 1
        raw = json.dumps(doc).encode()
        self.responses[1] = transport.FetchResult(200, raw, len(raw), sha256(raw).hexdigest(), 'identity')
        fetch = Mock(side_effect=self.responses)
        with self.assertRaisesRegex(ValueError, 'differs from immutable atlas'):
            evidence.collect(self.reader, self.out, fetch=fetch, pause=Mock())
        self.assertEqual(fetch.call_count, 2)
        self.assertFalse(self.out.exists())

    def test_transport_failure_stops_without_output_or_retry(self):
        fetch = Mock(side_effect=transport.SourceError('upstream HTTP 429; no automatic retry'))
        with self.assertRaises(transport.SourceError):
            evidence.collect(self.reader, self.out, fetch=fetch, pause=Mock())
        fetch.assert_called_once()
        self.assertFalse(self.out.exists())
