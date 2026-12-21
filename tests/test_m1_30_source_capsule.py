"""Synthetic transport tests; no source or public release acceptance."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from tools.m1_30_source_capsule import PREFIX, digest, pack, unpack


class CapsuleTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / 'original.zip'
        self.capsule = self.root / 'source.xz.b64'
        self.members = {name: b'{}\n' for name in ('candidate.json', 'seeds.json', 'source-receipt.json')}
        self.members.update({f'raw/{edition}.wikipedia.{i}.json':
                             json.dumps({'title': 'Книга', 'i': i}, ensure_ascii=False).encode()
                             for edition in ('en', 'ru') for i in range(1, 16)})

    def archive(self):
        with ZipFile(self.source, 'w') as archive:
            for name, value in self.members.items():
                archive.writestr(PREFIX + name, value)
        return digest(self.source.read_bytes())

    def test_exact_roundtrip_and_determinism(self):
        pin = self.archive()
        data = pack(self.source, pin)
        self.assertEqual(data, pack(self.source, pin))
        self.capsule.write_bytes(data)
        self.assertEqual(unpack(self.capsule, digest(data), pin), self.members)

    def test_independent_pins(self):
        pin = self.archive()
        with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
            pack(self.source, '0' * 64)
        data = pack(self.source, pin)
        self.capsule.write_bytes(data)
        with self.assertRaisesRegex(ValueError, 'original ZIP pin'):
            unpack(self.capsule, digest(data), '0' * 64)
        self.capsule.write_bytes(data + b'\n')
        with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
            unpack(self.capsule, digest(data), pin)

    def test_unexpected_member(self):
        self.members['raw/../escape.json'] = b'{}'
        pin = self.archive()
        with self.assertRaisesRegex(ValueError, 'inventory'):
            pack(self.source, pin)

    def test_pack_cli_atomic_no_replace_and_exact_bytes(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from tools.m1_30_source_capsule import main

        pin = self.archive()
        expected = pack(self.source, pin)
        args = ['pack', str(self.source), str(self.capsule), '--original-sha256', pin]
        with redirect_stdout(StringIO()) as stdout:
            main(args)
        self.assertEqual(self.capsule.read_bytes(), expected)
        self.assertEqual(json.loads(stdout.getvalue())['capsule_sha256'], digest(expected))
        self.assertEqual(unpack(self.capsule, digest(expected), pin), self.members)
        with self.assertRaises(FileExistsError):
            main(args)
        self.assertEqual(self.capsule.read_bytes(), expected)
        self.assertEqual(sorted(self.root.iterdir()), sorted((self.source, self.capsule)))

    def test_pack_cli_failure_cleans_temp_and_allows_retry(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from tools.m1_30_source_capsule import main

        pin = self.archive()
        args = ['pack', str(self.source), str(self.capsule), '--original-sha256', pin]
        for target in ('os.fsync', 'os.link'):
            with self.subTest(target=target):
                with patch('tools.m1_30_source_capsule.' + target, side_effect=OSError('injected')):
                    with self.assertRaisesRegex(OSError, 'injected'):
                        main(args)
                self.assertEqual(list(self.root.iterdir()), [self.source])
        with redirect_stdout(StringIO()):
            main(args)
        self.assertEqual(self.capsule.read_bytes(), pack(self.source, pin))

    def test_short_write_never_exposes_final_capsule(self):
        from contextlib import contextmanager
        from tempfile import NamedTemporaryFile
        from unittest.mock import patch
        from tools.m1_30_source_capsule import _write_new_capsule

        @contextmanager
        def short_writer(**kwargs):
            with NamedTemporaryFile(**kwargs) as actual:
                class ShortWriter:
                    name = actual.name

                    def write(self, data):
                        return actual.write(data[:1])

                yield ShortWriter()

        with patch('tools.m1_30_source_capsule.NamedTemporaryFile', side_effect=short_writer):
            with self.assertRaisesRegex(OSError, 'incomplete capsule write'):
                _write_new_capsule(self.capsule, b'partial')
        self.assertEqual(list(self.root.iterdir()), [])


    def test_renderer_matches_full_zip_replay_on_synthetic_source(self):
        from test_m1_30_replay import ReplayTests
        from tools.m1_30_replay import replay as replay_zip
        from tools.m1_30_source_capsule import replay as replay_capsule

        fixture = ReplayTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        source, pin = fixture.archive()
        data = pack(source, pin)
        self.capsule.write_bytes(data)
        zip_output, capsule_output = self.root / 'zip', self.root / 'capsule'
        expected = replay_zip(source, zip_output, pin)
        actual = replay_capsule(self.capsule, capsule_output, digest(data), pin)
        self.assertEqual(actual['preview'], expected['preview'])
        for name in ('index.html', 'preview-manifest.json'):
            self.assertEqual((zip_output / name).read_bytes(),
                             (capsule_output / name).read_bytes())
        self.assertIn(b'SYNTHETIC TEST DATA', (capsule_output / 'index.html').read_bytes())

    def test_feedback_cli_parity_and_historical_synthetic_rejection(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from test_m1_30_replay import ReplayTests
        from tools.m1_30_replay import replay as replay_zip
        from tools.m1_30_source_capsule import main

        fixture = ReplayTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        source, pin = fixture.archive()
        data = pack(source, pin)
        self.capsule.write_bytes(data)
        zip_output, capsule_output = self.root / 'zip-feedback', self.root / 'capsule-feedback'
        expected = replay_zip(source, zip_output, pin, source_feedback=True)
        args = ['replay', str(self.capsule), str(capsule_output),
                '--original-sha256', pin, '--capsule-sha256', digest(data),
                '--source-feedback']
        with redirect_stdout(StringIO()) as stdout:
            main(args)
        actual = json.loads(stdout.getvalue())
        self.assertEqual(actual['preview'], expected['preview'])
        for name in ('index.html', 'preview-manifest.json'):
            self.assertEqual((zip_output / name).read_bytes(), (capsule_output / name).read_bytes())
        self.assertIn(b'id="source-feedback"', (capsule_output / 'index.html').read_bytes())
        self.assertIn(b'SYNTHETIC TEST DATA', (capsule_output / 'index.html').read_bytes())
        historical = self.root / 'historical'
        args[2] = str(historical)
        with self.assertRaisesRegex(ValueError, 'historical edition requires retained real-source evidence'):
            main(args + ['--historical-edition'])
        self.assertFalse(historical.exists())
        self.assertEqual(self.capsule.read_bytes(), data)

    def test_pack_rejects_replay_only_flags(self):
        from tools.m1_30_source_capsule import main

        pin = self.archive()
        for flag in ('--source-feedback', '--historical-edition'):
            with self.subTest(flag=flag), self.assertRaisesRegex(ValueError, 'replay-only'):
                main(['pack', str(self.source), str(self.capsule), '--original-sha256', pin, flag])
            self.assertFalse(self.capsule.exists())


if __name__ == '__main__':
    unittest.main()
