import unittest
from tools.m1_weekday_sensitivity import diagnose, extract, render, START, IDS
from datetime import timedelta
from hashlib import sha256
from unittest.mock import patch


class WeekdayTests(unittest.TestCase):
    def test_flat_and_broad_lift(self):
        self.assertFalse(diagnose([1]*35)['median']['direction_sensitive'])
        result = diagnose([1]*28 + [2]*7)
        self.assertEqual(result['median'], {'original': '7', 'min': '6', 'max': '6', 'direction_sensitive': False})

    def test_single_day_spike(self):
        result = diagnose([1]*34 + [10])
        for metric in ('median', 'adjacent'):
            self.assertEqual(result[metric], {'original': '9', 'min': '0', 'max': '9', 'direction_sensitive': True})

    def test_invalid(self):
        for data in ([0]*34, [0]*34+[-1], [0]*34+[True], [0]*34+[float('nan')]):
            with self.subTest(data=data), self.assertRaises(ValueError):
                diagnose(data)

    def test_real_curling_regression(self):
        result = diagnose([399,428,587,557,569,531,593,611,509,464,418,470,580,410,444,451,438,574,487,428,397,446,436,454,535,521,426,498,478,572,445,612,462,2194,870])
        self.assertEqual(result['median'], {'original':'2244','min':'553','max':'4589/2','direction_sensitive':False})
        self.assertEqual(result['adjacent'], {'original':'2317','min':'549','max':'2376','direction_sensitive':False})
        self.assertEqual(result['omissions'][5], {'weekday':'Friday','median':'553','adjacent':'549'})

    def test_synthetic_extraction_and_render(self):
        raw = ''.join(f'<h3 id="heading-{key}"{lang}>Synthetic &lt;x&gt;</h3>' + ''.join(
            f'<tr id="day-{key}-{d}"><th scope="row">{d}</th><td>1</td></tr>'
            for d in ((START+timedelta(days=i)).isoformat() for i in range(35))) for key in sorted(IDS) for lang in (' lang="ru"' if "-ru-" in key else "",)).encode()
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            extract(raw)
        with patch('tools.m1_weekday_sensitivity.PIN', sha256(raw).hexdigest()):
            result = extract(raw)
            self.assertEqual(len(result['rows']), 10)
            html = render(result)
            self.assertEqual(html, render(result))
            self.assertIn('Synthetic &lt;x&gt;', html)
            self.assertNotIn('Synthetic <x>', html)
            self.assertEqual(html.count('<caption>'), 10)
            self.assertEqual(html.count('<span lang="ru">Synthetic &lt;x&gt;</span> · RU</h2>'), 5)
            self.assertEqual(html.count('<span lang="en">Synthetic &lt;x&gt;</span> · EN</h2>'), 5)
            self.assertIn('<html lang="en">', html)
            self.assertIn('dated historical diagnostic', html)
            self.assertNotIn('offline diagnostic', html)
            self.assertEqual(result, extract(raw))
        incomplete = raw.replace(b'<td>1</td>', b'<td>?</td>', 1)
        with patch('tools.m1_weekday_sensitivity.PIN', sha256(incomplete).hexdigest()), self.assertRaises(ValueError):
            extract(incomplete)

    def test_dec06_low_volume_omissions(self):
        from tools.m1_weekday_sensitivity import DEC06_START
        # Transcribed from the retained Dec 6 daily table; not a new acquisition.
        counts = [0,3,0,1,1,3,1,5,1,0,3,1,3,4,4,1,5,2,4,1,1,3,1,2,2,1,3,1,1,2,1,4,4,2,2]
        result = diagnose(counts, DEC06_START)
        self.assertEqual(result['median']['original'], '1')
        self.assertEqual(result['adjacent']['original'], '3')
        self.assertEqual([o['weekday'] for o in result['omissions'] if int(o['adjacent']) <= 0], ['Friday'])
        from fractions import Fraction
        self.assertEqual([o['weekday'] for o in result['omissions'] if Fraction(o['median']) <= 0], ['Tuesday', 'Thursday', 'Friday'])

    def test_dec06_cli_and_archive_navigation(self):
        import csv
        from io import StringIO
        from tools import m1_weekday_sensitivity as source
        raw = ''.join(f'<h3 id="heading-{key}">Synthetic &amp; title</h3>' + ''.join(
            f'<tr id="day-{key}-{d}"><th scope="row">{d}</th><td>1</td></tr>'
            for d in ((source.DEC06_START+timedelta(days=i)).isoformat() for i in range(35)))
            for key in sorted(source.DEC06_IDS)).encode()
        with patch.object(source, 'DEC06_PIN', sha256(raw).hexdigest()):
            report = source.extract(raw, 'dec06-low-volume')
            html = source.render(report)
            self.assertEqual(html.count('<caption>'), 10)
            self.assertEqual(html.count('href="'+source.DEC06_SOURCE+'"'), 1)
            self.assertNotIn(source.DEC06_SOURCE+'#', html)
            self.assertIn('not asserted to be published', html)
            self.assertEqual(html.count('Latest complete week: 7 requests; prior four-week median: 7 requests.'), 10)
            rows = list(csv.DictReader(StringIO(source.render_csv(report))))
            self.assertEqual(len(rows), 80)
            self.assertTrue(all(row['source'] == source.DEC06_SOURCE for row in rows))
            with patch('sys.argv', ['weekday', 'reader.html', '--panel', 'dec06-low-volume', '--html']), \
                 patch.object(source.Path, 'read_bytes', return_value=raw), patch('sys.stdout', StringIO()) as output:
                source.main()
                self.assertEqual(output.getvalue(), html + '\n')
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                source.extract(raw)

    def test_html_cli_is_utf8_under_legacy_stdout_encodings(self):
        import os
        from pathlib import Path
        import subprocess
        import sys
        from tempfile import TemporaryDirectory
        from tools import m1_weekday_sensitivity as source

        # A synthetic complete bilingual cohort; no network or new observation.
        raw = ''.join(
            f'<h3 id="heading-{key}">{"Синтетика" if "-ru-" in key else "Synthetic"}</h3>' +
            ''.join(f'<tr id="day-{key}-{d}"><th scope="row">{d}</th><td>1</td></tr>'
                    for d in ((source.DEC06_START + timedelta(days=i)).isoformat() for i in range(35)))
            for key in sorted(source.DEC06_IDS)).encode('utf-8')
        pin = sha256(raw).hexdigest()
        with patch.object(source, 'DEC06_PIN', pin):
            expected = (source.render(source.extract(raw, 'dec06-low-volume')) + '\n').encode('utf-8')
        self.assertIn('Синтетика'.encode('utf-8'), expected)
        with TemporaryDirectory() as scratch:
            reader = Path(scratch) / 'synthetic.html'
            reader.write_bytes(raw)
            command = [sys.executable, '-c',
                       'import sys; from tools import m1_weekday_sensitivity as source; '
                       'source.DEC06_PIN = sys.argv.pop(1); source.main()',
                       pin, str(reader), '--panel', 'dec06-low-volume', '--html']
            for encoding in ('utf-8', 'cp1252:strict', 'ascii:strict'):
                with self.subTest(encoding=encoding):
                    actual = subprocess.check_output(command, cwd=Path(__file__).resolve().parents[1],
                                                     env=dict(os.environ, PYTHONIOENCODING=encoding), timeout=20)
                    self.assertEqual(actual, expected)

    def test_nov23_niche_real_reader_cli_and_csv(self):
        import csv
        import json
        from io import StringIO
        from pathlib import Path
        from tools import m1_weekday_sensitivity as source

        raw = (Path(__file__).resolve().parents[1] / "downloads" /
               "dayflare-19-2026-11-23-summary.html").read_bytes()
        report = source.extract(raw, "nov23-niche")
        self.assertEqual((report["observation_start"], report["observation_end"]),
                         ("2026-10-20", "2026-11-23"))
        self.assertEqual({row["id"] for row in report["rows"]}, source.NICHE19_IDS)
        self.assertEqual(sum(r["median"]["direction_sensitive"] for r in report["rows"]), 5)
        self.assertEqual(sum(r["adjacent"]["direction_sensitive"] for r in report["rows"]), 10)
        # Exact independent daily-table replay: Tuesday through Monday.
        underwater = next(r for r in report["rows"] if r["id"] == "detail-ru-wikipedia-5601656")
        self.assertEqual((underwater["latest_views"], underwater["prior_median_exact"]), (36, "34"))
        self.assertEqual(underwater["median"], {"original": "2", "min": "-13/2", "max": "6",
                                                "direction_sensitive": True})
        self.assertEqual(underwater["omissions"][0], {"weekday": "Tuesday", "median": "-13/2", "adjacent": "-1"})
        html = source.render(report)
        self.assertIn("5/19 median directions; 10/19 adjacent-week directions change.", html)
        self.assertEqual(html.count("<caption>"), 19)
        self.assertEqual(html.count("Latest complete week:"), 19)
        exported = source.render_csv(report)
        records = list(csv.DictReader(StringIO(exported)))
        self.assertEqual(len(records), 152)
        self.assertEqual(len({(r["title_history_id"], r["omitted_utc_weekday"]) for r in records}), 152)
        self.assertEqual(sum(r["days_per_week"] == "7" for r in records), 19)
        for args, expected in (([], json.dumps(report, ensure_ascii=True, indent=2) + "\n"),
                               (["--html"], html + "\n"), (["--csv"], exported)):
            with patch("sys.argv", ["weekday", "reader.html", "--panel", "nov23-niche", *args]), \
                 patch.object(source.Path, "read_bytes", return_value=raw), patch("sys.stdout", StringIO()) as output:
                source.main()
                self.assertEqual(output.getvalue(), expected)
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            source.extract(raw + b"\n", "nov23-niche")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            source.extract(raw, "nov28")


    def test_dec14_pinned_panel_csv_and_navigation(self):
        import csv
        from io import StringIO
        from tools import m1_weekday_sensitivity as source

        # Synthetic complete panel. Its pin is patched only inside this test.
        raw = ''.join(
            f'<h3 id="heading-{key}">Synthetic &amp; title</h3>' +
            ''.join(f'<tr id="day-{key}-{d}"><th scope="row">{d}</th><td>{10 if i == 34 else 1}</td></tr>'
                    for i in range(35)
                    for d in ((source.DEC14_START + timedelta(days=i)).isoformat(),))
            for key in sorted(source.DEC14_IDS)).encode()
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            source.extract(raw, 'dec14')
        with patch.object(source, 'DEC14_PIN', sha256(raw).hexdigest()):
            report = source.extract(raw, 'dec14')
            self.assertEqual((report['observation_start'], report['observation_end']),
                             ('2026-11-10', '2026-12-14'))
            self.assertEqual({r['id'] for r in report['rows']}, source.DEC14_IDS)
            self.assertEqual(len(report['rows']), 20)
            self.assertEqual(report['rows'][0]['omissions'][-1],
                             {'weekday': 'Monday', 'median': '0', 'adjacent': '0'})
            html = source.render(report)
            self.assertEqual(html.count('<caption>'), 20)
            self.assertEqual(html.count('Back to direction-sensitive histories'), 20)
            self.assertIn('20 of 20 histories change direction', html)
            self.assertIn(source.DEC14_ROUTE + '#detail-en-wikipedia-5134', html)
            self.assertNotIn('not asserted to be published', html)
            exported = source.render_csv(report)
            rows = list(csv.DictReader(StringIO(exported)))
            self.assertEqual(len(rows), 160)
            self.assertEqual(len({(r['title_history_id'], r['omitted_utc_weekday']) for r in rows}), 160)
            self.assertEqual(sum(r['days_per_week'] == '7' for r in rows), 20)
            self.assertTrue(all(r['source'] == source.DEC14_ROUTE for r in rows))
            with patch('sys.argv', ['weekday', 'reader.html', '--panel', 'dec14', '--csv']), \
                 patch.object(source.Path, 'read_bytes', return_value=raw), patch('sys.stdout', StringIO()) as output:
                source.main()
                self.assertEqual(output.getvalue(), exported)
        incomplete = raw.replace(b'<td>1</td>', b'<td>?</td>', 1)
        with patch.object(source, 'DEC14_PIN', sha256(incomplete).hexdigest()), self.assertRaises(ValueError):
            source.extract(incomplete, 'dec14')
        wrong_id = raw.replace(b'detail-en-wikipedia-5134', b'detail-en-wikipedia-999999')
        with patch.object(source, 'DEC14_PIN', sha256(wrong_id).hexdigest()), self.assertRaises(ValueError):
            source.extract(wrong_id, 'dec14')

    def test_dec14_real_music_and_chess_regressions(self):
        from tools.m1_weekday_sensitivity import DEC14_START
        # Exact daily counts transcribed from the immutable Dec14 reader.
        music = [2427,2305,2752,2741,1587,1687,2667,2566,2853,3499,3352,1630,
                 1606,2070,2284,1920,1765,1714,1638,1684,2502,2436,2519,2625,
                 2938,1751,1915,2677,2818,2468,2639,2703,1649,1554,2960]
        chess = [4373,3782,4457,4642,2911,2666,4028,4749,4533,4672,4606,2432,
                 2621,4009,3805,2954,2792,2897,2845,2969,4832,4643,4436,4541,
                 4837,4091,4035,6261,6900,5652,6453,7763,4074,3663,7231]
        result = diagnose(music, DEC14_START)
        self.assertEqual(result['median']['original'], '555/2')
        self.assertEqual(result['adjacent']['original'], '-70')
        self.assertTrue(result['median']['direction_sensitive'])
        self.assertTrue(result['adjacent']['direction_sensitive'])
        self.assertEqual(result['omissions'][0],
                         {'weekday': 'Tuesday', 'median': '-109', 'adjacent': '-452'})
        self.assertEqual(result['omissions'][3],
                         {'weekday': 'Friday', 'median': '414', 'adjacent': '165'})
        result = diagnose(chess, DEC14_START)
        self.assertEqual(result['median']['original'], '28991/2')
        self.assertEqual(result['adjacent']['original'], '8892')
        self.assertFalse(result['median']['direction_sensitive'])
        self.assertFalse(result['adjacent']['direction_sensitive'])


    def test_dec25_artifact_panel_and_csv(self):
        import csv
        from io import StringIO
        from tools import m1_weekday_sensitivity as source
        raw = ''.join(
            f'<h3 id="heading-{key}">Synthetic &amp; title</h3>' + ''.join(
                f'<tr id="day-{key}-{d}"><th scope="row">{d}</th><td>{10 if i == 34 else 1}</td></tr>'
                for i in range(35)
                for d in ((source.DEC25_START + timedelta(days=i)).isoformat(),))
            for key in sorted(source.DEC25_IDS)).encode()
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            source.extract(raw, 'dec25')
        with patch.object(source, 'DEC25_PIN', sha256(raw).hexdigest()):
            report = source.extract(raw, 'dec25')
            self.assertEqual((report['observation_start'], report['observation_end']),
                             ('2026-11-21', '2026-12-25'))
            self.assertEqual({r['id'] for r in report['rows']}, source.DEC14_IDS)
            self.assertEqual(report['rows'][0]['omissions'][-1],
                             {'weekday': 'Friday', 'median': '0', 'adjacent': '0'})
            html = source.render(report)
            self.assertIn('20 of 20 histories change direction', html)
            self.assertIn(source.DEC25_MEMBER, html)
            self.assertIn('not asserted to be published', html)
            self.assertNotIn(source.DEC25_SOURCE + '#', html)
            self.assertEqual(html.count('<caption>'), 20)
            exported = source.render_csv(report)
            rows = list(csv.DictReader(StringIO(exported)))
            self.assertEqual(len(rows), 160)
            self.assertEqual(len({(r['title_history_id'], r['omitted_utc_weekday']) for r in rows}), 160)
            self.assertEqual(sum(r['days_per_week'] == '7' for r in rows), 20)
            self.assertTrue(all(r['source'] == source.DEC25_SOURCE for r in rows))
            with patch('sys.argv', ['weekday', 'reader.html', '--panel', 'dec25', '--csv']), \
                 patch.object(source.Path, 'read_bytes', return_value=raw), patch('sys.stdout', StringIO()) as output:
                source.main()
                self.assertEqual(output.getvalue(), exported)
        incomplete = raw.replace(b'<td>1</td>', b'<td>?</td>', 1)
        with patch.object(source, 'DEC25_PIN', sha256(incomplete).hexdigest()), self.assertRaises(ValueError):
            source.extract(incomplete, 'dec25')
        wrong_id = raw.replace(b'detail-en-wikipedia-5134', b'detail-en-wikipedia-999999')
        with patch.object(source, 'DEC25_PIN', sha256(wrong_id).hexdigest()), self.assertRaises(ValueError):
            source.extract(wrong_id, 'dec25')

    def test_dec25_atomic_output_real_rendering(self):
        import json
        from io import StringIO
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from tools import m1_weekday_sensitivity as source
        raw = ''.join(
            f'<h3 id="heading-{key}">Synthetic — Тест</h3>' + ''.join(
                f'<tr id="day-{key}-{d}"><th scope="row">{d}</th><td>{10 if i == 34 else 1}</td></tr>'
                for i in range(35)
                for d in ((source.DEC25_START + timedelta(days=i)).isoformat(),))
            for key in sorted(source.DEC25_IDS)).encode('utf-8')
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            reader = root / 'reader.html'
            reader.write_bytes(raw)
            with patch.object(source, 'DEC25_PIN', sha256(raw).hexdigest()):
                report = source.extract(raw, 'dec25')
                cases = (
                    ([], json.dumps(report, ensure_ascii=True, indent=2) + '\n'),
                    (['--html'], source.render(report) + '\n'),
                    (['--csv'], source.render_csv(report)),
                )
                for i, (flags, expected) in enumerate(cases):
                    with self.subTest(flags=flags):
                        args = [str(reader), '--panel', 'dec25', *flags]
                        destination = root / f'report-{i}'
                        with patch('sys.stdout', StringIO()) as stdout:
                            source.main(args)
                            self.assertEqual(stdout.getvalue(), expected)
                        with patch('sys.stdout', StringIO()) as stdout:
                            source.main([*args, '--output', str(destination)])
                            self.assertEqual(stdout.getvalue(), '')
                        self.assertEqual(destination.read_bytes(), expected.encode('utf-8'))
                        with self.assertRaises(SystemExit) as failure:
                            source.main([*args, '--output', str(destination)])
                        self.assertEqual(failure.exception.code, 2)
                        self.assertEqual(destination.read_bytes(), expected.encode('utf-8'))
                failed = root / 'failed.csv'
                with patch('tools.m1_30_signal_csv.os.link', side_effect=OSError('link failed')):
                    with self.assertRaises(SystemExit) as failure:
                        source.main([str(reader), '--panel', 'dec25', '--csv', '--output', str(failed)])
                self.assertEqual(failure.exception.code, 2)
                self.assertFalse(failed.exists())
                self.assertFalse(list(root.glob('.dayflare-weekly-*')))
            rejected = root / 'rejected.html'
            with self.assertRaises(SystemExit) as failure:
                source.main([str(reader), '--panel', 'dec25', '--html', '--output', str(rejected)])
            self.assertEqual(failure.exception.code, 2)
            self.assertFalse(rejected.exists())
            self.assertFalse(list(root.glob('.dayflare-weekly-*')))

    def test_dec29_artifact_panel_and_csv(self):
        import csv
        from io import StringIO
        from tools import m1_weekday_sensitivity as source
        raw = ''.join(
            f'<h3 id="heading-{key}">Synthetic &amp; title</h3>' + ''.join(
                f'<tr id="day-{key}-{d}"><th scope="row">{d}</th><td>{10 if i == 34 else 1}</td></tr>'
                for i in range(35)
                for d in ((source.DEC29_START + timedelta(days=i)).isoformat(),))
            for key in sorted(source.DEC29_IDS)).encode()
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            source.extract(raw, 'dec29')
        with patch.object(source, 'DEC29_PIN', sha256(raw).hexdigest()):
            report = source.extract(raw, 'dec29')
            self.assertEqual((report['observation_start'], report['observation_end']),
                             ('2026-11-25', '2026-12-29'))
            self.assertEqual({r['id'] for r in report['rows']}, source.DEC14_IDS)
            self.assertEqual(report['rows'][0]['omissions'][-1],
                             {'weekday': 'Tuesday', 'median': '0', 'adjacent': '0'})
            html = source.render(report)
            self.assertIn('20 of 20 histories change direction', html)
            self.assertIn(source.DEC29_MEMBER, html)
            self.assertIn('not asserted to be published', html)
            self.assertNotIn(source.DEC29_SOURCE + '#', html)
            self.assertEqual(html.count('<caption>'), 20)
            exported = source.render_csv(report)
            rows = list(csv.DictReader(StringIO(exported)))
            self.assertEqual(len(rows), 160)
            self.assertEqual(len({(r['title_history_id'], r['omitted_utc_weekday']) for r in rows}), 160)
            self.assertEqual(sum(r['days_per_week'] == '7' for r in rows), 20)
            self.assertTrue(all(r['source'] == source.DEC29_SOURCE for r in rows))
            with patch('sys.argv', ['weekday', 'reader.html', '--panel', 'dec29', '--csv']), \
                 patch.object(source.Path, 'read_bytes', return_value=raw), patch('sys.stdout', StringIO()) as output:
                source.main()
                self.assertEqual(output.getvalue(), exported)
        incomplete = raw.replace(b'<td>1</td>', b'<td>?</td>', 1)
        with patch.object(source, 'DEC29_PIN', sha256(incomplete).hexdigest()), self.assertRaises(ValueError):
            source.extract(incomplete, 'dec29')
        wrong_id = raw.replace(b'detail-en-wikipedia-5134', b'detail-en-wikipedia-999999')
        with patch.object(source, 'DEC29_PIN', sha256(wrong_id).hexdigest()), self.assertRaises(ValueError):
            source.extract(wrong_id, 'dec29')

    def test_dec29_real_cinema_regression(self):
        from tools.m1_weekday_sensitivity import DEC29_START
        # Exact daily counts from the pinned staged Dec29 Russian Cinema reader.
        cinema = [114, 139, 134, 144, 164, 124, 124, 146, 150, 135, 165, 171,
                  141, 153, 154, 151, 123, 169, 157, 118, 134, 108, 127, 163,
                  135, 158, 101, 124, 126, 113, 116, 135, 136, 241, 107]
        result = diagnose(cinema, DEC29_START)
        self.assertEqual(result['median']['original'], '-1/2')
        self.assertEqual(result['adjacent']['original'], '58')
        self.assertTrue(result['median']['direction_sensitive'])
        self.assertTrue(result['adjacent']['direction_sensitive'])
        self.assertEqual(result['omissions'][5],
                         {'weekday': 'Monday', 'median': '-241/2', 'adjacent': '-82'})
