"""Synthetic boundary controls, not additional Wikimedia observations."""
import csv
from datetime import timedelta
from hashlib import sha256
from unittest.mock import patch
from fractions import Fraction
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from tools import m1_one_request_sensitivity as diagnostic
from tools import m1_weekday_sensitivity as source


class OneRequestSensitivityTests(unittest.TestCase):
    def test_tiny_and_zero_baseline(self):
        self.assertEqual(diagnostic.measure([0, 0, 1, 1, 1]),
                         (Fraction(1, 2), Fraction(1, 2), Fraction(1), 0))
        self.assertEqual(diagnostic.measure([0, 0, 1, 1, 2])[2], Fraction(3))
        self.assertIsNone(diagnostic.measure([0, 0, 0, 1, 1])[2])
        self.assertIsNone(diagnostic.measure([0, 0, 0, 0, 0])[2])

    def test_invalid_counts(self):
        for weeks in ([1]*4, [1]*6, [1, 2, 3, 4, -1], [1, 2, 3, 4, True],
                      [1, 2, 3, 4, 1.0], [1, 2, 3, 4, None]):
            with self.subTest(weeks=weeks), self.assertRaises(ValueError):
                diagnostic.measure(weeks)

    def test_single_change_and_zero_removal(self):
        original = [0, 1, 2, 3, 4]
        variants = list(diagnostic.scenarios(original))
        self.assertEqual(len(variants), 10)
        self.assertEqual(variants[0], (0, 0, tuple(original)))
        for week, change, totals in variants[1:]:
            self.assertEqual([x-y for x, y in zip(totals, original)],
                             [change if i == week else 0 for i in range(1, 6)])
            self.assertGreaterEqual(min(totals), 0)
        self.assertEqual(original, [0, 1, 2, 3, 4])

    def test_csv_exact_and_deterministic(self):
        report = {"source": "synthetic", "source_html_sha256": "synthetic",
                  "observation_start": "2026-10-28", "observation_end": "2026-12-01",
                  "rows": [{"id": "detail-ru-wikipedia-1", "title": 'Тест, "пример"',
                            "weeks": [0, 0, 1, 1, 1]}]}
        raw = diagnostic.render_csv(report)
        self.assertEqual(raw, diagnostic.render_csv(report))
        rows = list(csv.DictReader(StringIO(raw)))
        self.assertEqual(len(rows), 9)
        self.assertEqual(rows[0]["scenario"], "observed")
        self.assertEqual(rows[0]["title"], 'Тест, "пример"')
        self.assertEqual(rows[0]["relative_lift_numerator"], "1")
        self.assertEqual(rows[0]["relative_lift_denominator"], "1")
        self.assertTrue(all(r["scenario"] == "hypothetical" for r in rows[1:]))
        zero = [r for r in rows if r["relative_status"] == "zero_baseline"]
        self.assertEqual(len(zero), 2)
        self.assertTrue(all(not r["relative_lift_numerator"] and
                            not r["relative_lift_denominator"] for r in zero))
        for r in rows:
            self.assertEqual(r["source"], "synthetic")
            self.assertEqual(r["edition"], "ru")

    def test_real_source_guard_rejects_unpinned_bytes(self):
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            diagnostic.build(b"not the pinned reader")

    def test_dec06_panel_pin_and_complete_history(self):
        # Synthetic HTML checks the existing extraction path; not source evidence.
        self.assertEqual(source.DEC06_PIN,
                         "940555867a024d0fdbf80fc462c4e378f09bbef36e18b39a6bb9d3d072c5ad0b")
        chunks = []
        for key in sorted(source.DEC06_IDS):
            chunks.append(f'<h3 id="heading-{key}">Synthetic title</h3>')
            for i in range(35):
                day = (source.DEC06_START + timedelta(days=i)).isoformat()
                chunks.append(f'<tr id="day-{key}-{day}"><th scope="row">{day}</th><td>1</td></tr>')
        raw = "".join(chunks).encode()
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            diagnostic.build(raw, "dec06-low-volume")
        with patch.object(source, "DEC06_PIN", sha256(raw).hexdigest()):
            output = diagnostic.build(raw, "dec06-low-volume")
            self.assertEqual(output, diagnostic.build(raw, "dec06-low-volume"))
            rows = list(csv.DictReader(StringIO(output)))
            self.assertEqual(len(rows), 110)
            self.assertEqual({r["title_history_id"] for r in rows}, source.DEC06_IDS)
            self.assertEqual({r["source"] for r in rows}, {source.DEC06_SOURCE})
            self.assertEqual({r["observation_start"] for r in rows}, {"2026-11-02"})
            self.assertEqual({r["observation_end"] for r in rows}, {"2026-12-06"})
            self.assertEqual(sum(r["scenario"] == "observed" for r in rows), 10)
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                diagnostic.build(raw)  # old default must not accept Dec 6
        incomplete = "".join(chunks[:-1]).encode()
        with patch.object(source, "DEC06_PIN", sha256(incomplete).hexdigest()):
            with self.assertRaisesRegex(ValueError, "incomplete daily table"):
                diagnostic.build(incomplete, "dec06-low-volume")
        with self.assertRaisesRegex(ValueError, "unknown one-request panel"):
            diagnostic.build(raw, "unknown")


    def test_dec14_panel_pin_and_complete_history(self):
        # Synthetic transport fixture, not additional Wikimedia observations.
        self.assertEqual(source.DEC14_PIN,
                         "297688ba0c1efc01b08eb1e42ed139a1ca38604eee1671e87a1fb1a11d682b35")
        chunks = []
        for key in sorted(source.DEC14_IDS):
            chunks.append(f'<h3 id="heading-{key}">Synthetic title</h3>')
            for i in range(35):
                day = (source.DEC14_START + timedelta(days=i)).isoformat()
                chunks.append(f'<tr id="day-{key}-{day}"><th scope="row">{day}</th><td>{1+i//7}</td></tr>')
        raw = "".join(chunks).encode()
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            diagnostic.build(raw, "dec14")
        with patch.object(source, "DEC14_PIN", sha256(raw).hexdigest()):
            output = diagnostic.build(raw, "dec14")
            self.assertEqual(output, diagnostic.build(raw, "dec14"))
            rows = list(csv.DictReader(StringIO(output)))
            self.assertEqual(len(rows), 220)
            self.assertEqual({r["title_history_id"] for r in rows}, source.DEC14_IDS)
            self.assertEqual({r["source"] for r in rows}, {source.DEC14_ROUTE})
            self.assertEqual({r["observation_start"] for r in rows}, {"2026-11-10"})
            self.assertEqual({r["observation_end"] for r in rows}, {"2026-12-14"})
            observed = [r for r in rows if r["scenario"] == "observed"]
            self.assertEqual(len(observed), 20)
            self.assertEqual({tuple(r[f"week{i}"] for i in range(1, 6))
                              for r in observed}, {("7", "14", "21", "28", "35")})
            self.assertEqual({r["median_delta_numerator"] for r in observed}, {"35"})
            self.assertEqual({r["median_delta_denominator"] for r in observed}, {"2"})
            self.assertEqual({r["prior_week_delta_requests"] for r in observed}, {"7"})
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                diagnostic.build(raw)
        incomplete = "".join(chunks[:-1]).encode()
        with patch.object(source, "DEC14_PIN", sha256(incomplete).hexdigest()):
            with self.assertRaisesRegex(ValueError, "incomplete daily table"):
                diagnostic.build(incomplete, "dec14")


    def test_dec25_panel_pin_and_complete_history(self):
        # Synthetic transport fixture, not additional Wikimedia observations.
        self.assertEqual(source.DEC25_PIN,
                         "bb0fec9cc9501b956f30bd0209ce2852b0c64068e6f09436ebae180dc4c82507")
        chunks = []
        for key in sorted(source.DEC25_IDS):
            chunks.append(f'<h3 id="heading-{key}">Synthetic title</h3>')
            for i in range(35):
                day = (source.DEC25_START + timedelta(days=i)).isoformat()
                chunks.append(f'<tr id="day-{key}-{day}"><th scope="row">{day}</th><td>{1+i//7}</td></tr>')
        raw = "".join(chunks).encode()
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            diagnostic.build(raw, "dec25")
        with patch.object(source, "DEC25_PIN", sha256(raw).hexdigest()):
            output = diagnostic.build(raw, "dec25")
            self.assertEqual(output, diagnostic.build(raw, "dec25"))
            rows = list(csv.DictReader(StringIO(output)))
            self.assertEqual(len(rows), 220)
            self.assertEqual({r["title_history_id"] for r in rows}, source.DEC25_IDS)
            self.assertEqual(len({(r["title_history_id"], r["changed_utc_week"],
                                   r["request_adjustment"]) for r in rows}), 220)
            reader = diagnostic.build(raw, "dec25", html=True)
            self.assertEqual(reader.count("<details "), 20)
            self.assertIn("200 hypothetical variants", reader)
            self.assertEqual(output, diagnostic.build(raw, "dec25"))
            self.assertEqual({r["source"] for r in rows}, {source.DEC25_SOURCE})
            self.assertEqual({r["source_html_sha256"] for r in rows}, {sha256(raw).hexdigest()})
            self.assertEqual({r["observation_start"] for r in rows}, {"2026-11-21"})
            self.assertEqual({r["observation_end"] for r in rows}, {"2026-12-25"})
            observed = [r for r in rows if r["scenario"] == "observed"]
            self.assertEqual(len(observed), 20)
            self.assertEqual({tuple(r[f"week{i}"] for i in range(1, 6))
                              for r in observed}, {("7", "14", "21", "28", "35")})
            self.assertEqual({r["median_delta_numerator"] for r in observed}, {"35"})
            self.assertEqual({r["median_delta_denominator"] for r in observed}, {"2"})
            self.assertEqual({r["prior_week_delta_requests"] for r in observed}, {"7"})
            for panel in ("dec1-signal", "dec06-low-volume", "dec14"):
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    diagnostic.build(raw, panel)
        incomplete = "".join(chunks[:-1]).encode()
        with patch.object(source, "DEC25_PIN", sha256(incomplete).hexdigest()):
            with self.assertRaisesRegex(ValueError, "incomplete daily table"):
                diagnostic.build(incomplete, "dec25")
        wrong_day = raw.replace(b'>2026-11-21</th>', b'>2026-11-22</th>', 1)
        self.assertNotEqual(wrong_day, raw)
        with patch.object(source, "DEC25_PIN", sha256(wrong_day).hexdigest()):
            with self.assertRaisesRegex(ValueError, "unexpected daily date or order"):
                diagnostic.build(wrong_day, "dec25")
        duplicate = raw + chunks[-1].encode()
        with patch.object(source, "DEC25_PIN", sha256(duplicate).hexdigest()):
            with self.assertRaisesRegex(ValueError, "unexpected daily date or order"):
                diagnostic.build(duplicate, "dec25")



    def test_dec29_pinned_reader_one_request_boundary(self):
        # Synthetic daily allocation of an independently observed Cinema weekly
        # vector; not new provider evidence. Other histories are synthetic.
        self.assertEqual(source.DEC29_PIN,
                         "517c930f3f548975a50a51262cef37a29a89cd2c87a1087340f324b0a4ca2b0d")
        cinema = "detail-ru-wikipedia-1200"
        chunks = []
        for key in sorted(source.DEC29_IDS):
            chunks.append(f'<h3 id="heading-{key}">Synthetic {key}</h3>')
            weeks = [943, 1061, 1006, 916, 974] if key == cinema else [70, 140, 210, 280, 350]
            daily = [n for w in weeks for n in [w] + [0]*6]
            for i, n in enumerate(daily):
                day = (source.DEC29_START + timedelta(days=i)).isoformat()
                chunks.append(f'<tr id="day-{key}-{day}"><th scope="row">{day}</th><td>{n}</td></tr>')
        raw = "".join(chunks).encode()
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            diagnostic.build(raw, "dec29")
        with patch.object(source, "DEC29_PIN", sha256(raw).hexdigest()):
            output = diagnostic.build(raw, "dec29")
            self.assertEqual(output, diagnostic.build(raw, "dec29"))
            rows = list(csv.DictReader(StringIO(output)))
            self.assertEqual(len(rows), 220)
            self.assertEqual({r["title_history_id"] for r in rows}, source.DEC29_IDS)
            self.assertEqual({r["source"] for r in rows}, {source.DEC29_SOURCE})
            self.assertEqual({r["source_html_sha256"] for r in rows}, {sha256(raw).hexdigest()})
            self.assertEqual({r["observation_start"] for r in rows}, {"2026-11-25"})
            self.assertEqual({r["observation_end"] for r in rows}, {"2026-12-29"})
            self.assertEqual(sum(r["scenario"] == "observed" for r in rows), 20)
            picked = {(r["changed_utc_week"], r["request_adjustment"]): r
                      for r in rows if r["title_history_id"] == cinema}
            observed = picked[("", "0")]
            self.assertEqual((observed["median_delta_numerator"],
                              observed["median_delta_denominator"],
                              observed["prior_week_delta_requests"]), ("-1", "2", "58"))
            positive = picked[("5", "1")]
            self.assertEqual((positive["median_delta_numerator"],
                              positive["median_delta_denominator"],
                              positive["prior_week_delta_requests"]), ("1", "2", "59"))
            self.assertEqual(picked[("1", "-1")]["median_delta_numerator"], "0")
            self.assertEqual(picked[("3", "-1")]["median_delta_numerator"], "0")
            reader = diagnostic.build(raw, "dec29", html=True)
            self.assertEqual(reader.count("<details "), 20)
            self.assertIn("200 hypothetical variants", reader)
            self.assertIn("Median direction changes: 1/20", reader)
            self.assertIn("Prior-week direction changes: 0/20", reader)
            self.assertIn("Local diagnostic", reader)
            for panel in ("dec1-signal", "dec06-low-volume", "dec14", "dec25"):
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    diagnostic.build(raw, panel)
            stdout = SimpleNamespace(buffer=BytesIO())
            with patch.object(diagnostic.Path, "read_bytes", return_value=raw), \
                 patch.object(diagnostic.sys, "stdout", stdout):
                diagnostic.main(["reader.html", "--panel", "dec29"])
            self.assertEqual(stdout.buffer.getvalue(), output.encode("utf-8"))
        incomplete = "".join(chunks[:-1]).encode()
        with patch.object(source, "DEC29_PIN", sha256(incomplete).hexdigest()):
            with self.assertRaisesRegex(ValueError, "incomplete daily table"):
                diagnostic.build(incomplete, "dec29")
        wrong_day = raw.replace(b'>2026-11-25</th>', b'>2026-11-26</th>', 1)
        self.assertNotEqual(wrong_day, raw)
        with patch.object(source, "DEC29_PIN", sha256(wrong_day).hexdigest()):
            with self.assertRaisesRegex(ValueError, "unexpected daily date or order"):
                diagnostic.build(wrong_day, "dec29")


class OneRequestOutputTests(unittest.TestCase):
    def test_atomic_file_output_and_stdout_parity(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            reader = root / 'reader.html'
            reader.write_bytes(b'pinned input')
            for flags, payload in (([], 'CSV,Тест\n'), (['--html'], '<p>Тест</p>\n')):
                with self.subTest(flags=flags), patch.object(diagnostic, 'build', return_value=payload) as build:
                    out = root / ('report.html' if flags else 'report.csv')
                    stdout = SimpleNamespace(buffer=BytesIO())
                    with patch.object(diagnostic.sys, 'stdout', stdout):
                        diagnostic.main([str(reader), '--panel', 'dec25', *flags])
                        diagnostic.main([str(reader), '--panel', 'dec25', *flags, '--output', str(out)])
                    self.assertEqual(stdout.buffer.getvalue(), payload.encode('utf-8'))
                    self.assertEqual(out.read_bytes(), stdout.buffer.getvalue())
                    build.assert_called_with(b'pinned input', 'dec25', html=bool(flags))
                    self.assertEqual(list(root.glob('.dayflare-weekly-*')), [])

    def test_rejected_input_and_output_leave_no_partial_file(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            reader = root / 'reader.html'
            reader.write_bytes(b'wrong input')
            out = root / 'report.csv'
            args = [str(reader), '--output', str(out)]
            with patch.object(diagnostic, 'build', side_effect=ValueError('SHA-256 mismatch')), patch.object(diagnostic.sys, 'stderr', StringIO()):
                with self.assertRaises(SystemExit) as exc:
                    diagnostic.main(args)
                self.assertEqual(exc.exception.code, 2)
            self.assertFalse(out.exists())
            with patch.object(diagnostic, 'build', return_value='complete\n'), patch.object(diagnostic.sys, 'stderr', StringIO()):
                with patch('tools.m1_30_signal_csv.os.link', side_effect=OSError('link failed')):
                    with self.assertRaises(SystemExit) as exc:
                        diagnostic.main(args)
                    self.assertEqual(exc.exception.code, 2)
                self.assertFalse(out.exists())
                out.write_bytes(b'keep me')
                with self.assertRaises(SystemExit) as exc:
                    diagnostic.main(args)
                self.assertEqual(exc.exception.code, 2)
                self.assertEqual(out.read_bytes(), b'keep me')
            self.assertEqual(list(root.glob('.dayflare-weekly-*')), [])


if __name__ == "__main__":
    unittest.main()
