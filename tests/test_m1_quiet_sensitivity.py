import unittest
import csv
import json
from io import BytesIO, StringIO, TextIOWrapper
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from tools import m1_weekday_sensitivity as source
from tools import m1_quiet_sensitivity as quiet


class QuietSensitivityTests(unittest.TestCase):
    def test_return_and_first_flare_are_distinct(self):
        p = (20, 2, 4)
        self.assertTrue(quiet.assess([100, 100, 30, 50, 100], p)["matched"])
        self.assertFalse(quiet.assess([0, 0, 0, 0, 100], p)["earlier_activity"])
        self.assertFalse(quiet.assess([1, 1, 0, 0, 100], p)["matched"])
        self.assertFalse(quiet.assess([0, 200, 0, 0, 100], p)["matched"])

    def test_boundary_and_distinct_quiet_recovery_gates(self):
        self.assertTrue(quiet.assess([21, 22, 10, 10, 22], (20, 2, 4))["matched"])
        self.assertFalse(quiet.assess([21, 22, 10, 11, 22], (20, 2, 4))["quiet"])
        self.assertFalse(quiet.assess([100, 100, 75, 75, 75], (20, 3, 3))["matched"])
        self.assertEqual(quiet.assess([100, 100, 30, 30, 74], (20, 2, 3)),
                         {"earlier_activity": True, "quiet": True, "matched": False})

    def test_missing_and_invalid_are_not_zero(self):
        for weeks in ([1]*4, [1]*6, [1, 1, None, 1, 1], [True]*5, [-1]*5, [2**53]*5):
            with self.subTest(weeks=weeks), self.assertRaises(ValueError):
                quiet.assess(weeks, (20, 2, 3))
        with self.assertRaises(ValueError):
            quiet.assess([1]*5, (0, 2, 3))

    def test_real_weekly_projection(self):
        # Independently transcribed from the pinned Dec 1 signal reader's daily tables.
        # This is a calculation regression, not an upstream retrieval or source-byte test.
        weeks = [[3464,3283,4278,2979,2997], [490,569,608,561,917], [431,446,479,484,474],
                 [790,894,971,734,778], [810,728,800,809,726], [760,812,940,828,760],
                 [72,80,75,68,52], [128,99,118,121,112], [92,32,62,52,48], [56,49,55,62,73]]
        profiles = quiet.summarize([{"id": str(i), "weeks": w} for i, w in enumerate(weeks)])
        self.assertEqual(len(profiles), 12)
        self.assertEqual([p["eligible"] for p in profiles], [10]*6 + [6]*6)
        self.assertTrue(all(p["quiet"] == 0 and p["matches"] == [] for p in profiles))

    def test_render_keeps_evidence_and_exploratory_scope(self):
        rows = [{"id": "detail-en-wikipedia-4444", "title": "A & B", "weeks": [100,100,30,30,100]}]
        report = {"source": "https://example.org/atlas.html", "source_html_sha256": "a"*64,
                  "observation_start": "2026-10-28", "observation_end": "2026-12-01",
                  "title_histories": 1, "daily_observations": 35, "rows": rows,
                  "profiles": quiet.summarize(rows)}
        html = quiet.render(report)
        self.assertIn("Hypothetical profiles only", html)
        self.assertIn('<span lang="en">A &amp; B</span>', html)
        self.assertIn("https://example.org/atlas.html#detail-en-wikipedia-4444", html)
        self.assertEqual(html.count('<table>'), 2)
        self.assertEqual(html, quiet.render(report))
        self.assertIn("8 of 12 experimental profiles found a match.", html)
        self.assertIn("1 of 1 selected title histories matched at least one profile.", html)
        self.assertLess(html.index('id="quiet-outcome"'), html.index("<table>"))
        self.assertEqual(html.count('aria-describedby="table-guide"'), 2)

    def test_per_title_gate_counts_and_summary(self):
        cases = [
            ([100, 100, 30, 30, 100], (12, 8, 8)),
            ([100, 100, 75, 75, 75], (12, 4, 0)),
            ([100]*5, (12, 0, 0)),
            ([20, 20, 0, 0, 20], (6, 6, 6)),
            ([0, 0, 0, 0, 100], (0, 0, 0)),
        ]
        for weeks, counts in cases:
            with self.subTest(weeks=weeks):
                self.assertEqual(quiet.gate_counts(weeks), counts)
        with self.assertRaises(ValueError):
            quiet.gate_counts([1]*4)

    def test_summary_deduplicates_titles_and_reports_zero(self):
        rows = [{"id": "detail-ru-wikipedia-42", "title": "Тест", "weeks": [100,100,30,30,100]},
                {"id": "detail-en-wikipedia-43", "title": "Steady", "weeks": [100]*5}]
        report = {"source": "https://example.org/atlas.html", "source_html_sha256": "a"*64,
                  "observation_start": "2026-10-28", "observation_end": "2026-12-01",
                  "title_histories": 2, "daily_observations": 70, "rows": rows,
                  "profiles": quiet.summarize(rows)}
        html = quiet.render(report)
        self.assertIn("8 of 12 experimental profiles found a match.", html)
        self.assertIn("1 of 2 selected title histories matched at least one profile.", html)
        self.assertIn('class="gate-summary">Activity 12/12 · Quiet 8/12 · Match 8/12</small>', html)
        self.assertIn('class="gate-summary">Activity 12/12 · Quiet 0/12 · Match 0/12</small>', html)
        self.assertIn('<span lang="ru">Тест</span>', html)
        rows[0]["weeks"] = [100]*5
        report["profiles"] = quiet.summarize(rows)
        html = quiet.render(report)
        self.assertIn("0 of 12 experimental profiles found a match.", html)
        self.assertIn("0 of 2 selected title histories matched at least one profile.", html)

    def test_matching_profile_links_exact_title_rows_without_artifact_fragments(self):
        rows = [{"id": "detail-en-wikipedia-42", "title": "Same & title", "weeks": [100,100,30,30,100]},
                {"id": "detail-ru-wikipedia-42", "title": "Same & title", "weeks": [100,100,30,30,100]},
                {"id": "detail-en-wikipedia-43", "title": "Steady", "weeks": [100]*5}]
        report = {"source": source.DEC06_SOURCE, "source_html_sha256": "a"*64,
                  "observation_start": "2026-11-02", "observation_end": "2026-12-06",
                  "title_histories": 3, "daily_observations": 105, "rows": rows,
                  "profiles": quiet.summarize(rows)}
        html = quiet.render(report)
        for key in ("detail-en-wikipedia-42", "detail-ru-wikipedia-42"):
            self.assertEqual(html.count('id="quiet-'+key+'" tabindex="-1"'), 1)
            self.assertEqual(html.count('href="#quiet-'+key+'"'), 8)
        self.assertIn('<a href="#quiet-detail-ru-wikipedia-42"><span lang="ru">Same &amp; title</span> · RU</a>', html)
        self.assertNotIn('href="#quiet-detail-en-wikipedia-43"', html)
        self.assertNotIn(source.DEC06_SOURCE+"#", html)
        self.assertEqual(html, quiet.render(report))
        report["profiles"][0]["matches"] = ["unknown"]
        with self.assertRaisesRegex(ValueError, "unknown matching title identity"):
            quiet.render(report)
        report["profiles"] = quiet.summarize([{**row, "weeks": [100]*5} for row in rows])
        with self.assertRaisesRegex(ValueError, "profile replay mismatch"):
            quiet.render(report)
        report["rows"] = [{**row, "weeks": [100]*5} for row in rows]
        self.assertNotIn('href="#quiet-', quiet.render(report))
        self.assertNotIn('id="quiet-detail-', quiet.render(report))

    def test_explained_csv_exact_margins_and_identity(self):
        rows = [{"id": "detail-en-wikipedia-42", "title": "Same", "weeks": [21,22,10,10,22]},
                {"id": "detail-ru-wikipedia-42", "title": "Same", "weeks": [100,100,75,75,75]},
                {"id": "detail-en-wikipedia-43", "title": "First flare", "weeks": [0,0,0,0,100]}]
        report = {"method": quiet.VERSION, "source": source.DEC03_ROUTE, "source_html_sha256": "a"*64,
                  "observation_start": "2026-10-30", "observation_end": "2026-12-03",
                  "scope": "exploratory", "rows": rows, "profiles": quiet.summarize(rows)}
        output = quiet.render_explained_csv(report)
        self.assertEqual(output, quiet.render_explained_csv(report))
        records = list(csv.DictReader(StringIO(output)))
        self.assertEqual(len(records), 36)
        self.assertEqual(len({(r["local_title_id"], r["floor_each_earlier_week"],
                               r["quiet_max_fraction"], r["recovery_min_fraction"]) for r in records}), 36)
        self.assertTrue(all(r["source_html_sha256"] == "a"*64 and r["method"] == quiet.VERSION
                            and r["source"] == source.DEC03_ROUTE for r in records))

        def pick(key, q, r):
            return next(row for row in records if row["local_title_id"] == key
                        and row["floor_each_earlier_week"] == "20"
                        and row["quiet_max_fraction"] == q and row["recovery_min_fraction"] == r)
        a = pick("detail-en-wikipedia-42", "1/2", "1")
        self.assertEqual([a[k] for k in ("earlier_activity_margin_requests", "quiet_ceiling_margin_requests",
                                         "strict_increase_margin_requests", "recovery_floor_margin_requests",
                                         "matched", "failed_constraints")], ["1", "3/4", "12", "1/2", "1", ""])
        b = pick("detail-ru-wikipedia-42", "3/4", "3/4")
        self.assertEqual((b["strict_increase_margin_requests"], b["failed_constraints"], b["matched"]),
                         ("0", "strict_increase", "0"))
        self.assertTrue(all(r["matched"] == "0" and "earlier_activity" in r["failed_constraints"]
                            for r in records if r["local_title_id"] == "detail-en-wikipedia-43"))
        self.assertNotIn("First flare", output)  # stable IDs, not spreadsheet title text
        report["profiles"][0]["matches"] = ["unknown"]
        with self.assertRaisesRegex(ValueError, "profile replay mismatch"):
            quiet.render_explained_csv(report)
        rows[1]["id"] = rows[0]["id"]
        report["profiles"] = quiet.summarize(rows)
        with self.assertRaisesRegex(ValueError, "duplicate local title identity"):
            quiet.render_explained_csv(report)

    def test_dec03_cli_exact_window_and_hosted_evidence(self):
        chunks = []
        for key in sorted(source.IDS):
            title = "Синтетическая тема" if "-ru-" in key else "Synthetic title"
            chunks.append(f'<h3 id="heading-{key}">{title}</h3>')
            for i in range(35):
                day = (source.DEC03_START + timedelta(days=i)).isoformat()
                chunks.append(f'<tr id="day-{key}-{day}"><th scope="row">{day}</th><td>20</td></tr>')
        raw = "".join(chunks).encode("utf-8")
        with patch.object(source, "DEC03_PIN", sha256(raw).hexdigest()):
            report = quiet.build(raw, "dec03")
            self.assertEqual((report["observation_start"], report["observation_end"]),
                             ("2026-10-30", "2026-12-03"))
            self.assertEqual(report["daily_observations"], 350)
            self.assertEqual({row["id"] for row in report["rows"]}, source.IDS)
            self.assertTrue(all(row["weeks"] == [140]*5 for row in report["rows"]))
            self.assertTrue(all(p["eligible"] == 10 and p["quiet"] == 0 and not p["matches"]
                                for p in report["profiles"]))
            html = quiet.render(report)
            for key in source.IDS:
                self.assertIn(source.DEC03_ROUTE + "#" + key, html)
            self.assertNotIn("Retained source archive", html)
            explained = quiet.render_explained_csv(report)
            records = list(csv.DictReader(StringIO(explained)))
            self.assertEqual(len(records), 120)
            self.assertTrue(all(r["matched"] == "0" and "quiet_ceiling" in r["failed_constraints"] for r in records))
            for args, expected in (([], json.dumps(report, ensure_ascii=False, indent=2) + "\n"),
                                   (["--html"], html + "\n"), (["--explained-csv"], explained)):
                with patch("sys.argv", ["quiet", "reader.html", "--panel", "dec03", *args]), \
                     patch.object(quiet.Path, "read_bytes", return_value=raw), \
                     patch("sys.stdout", StringIO()) as output:
                    quiet.main()
                    self.assertEqual(output.getvalue(), expected)
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                quiet.build(raw + b"\n", "dec03")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                quiet.build(raw, "dec1-signal")

    def test_nov23_niche_retained_reader(self):
        # Independent extraction of the 665 daily table rows at Git blob
        # b5f88431d31c99f30c5106d1118abc21cd76dee2. Not new provider retrieval.
        oracle = {
            "en-10011": [5725, 5496, 4839, 5138, 4370],
            "en-21489": [1393, 1411, 1228, 1586, 1344],
            "en-34526": [2193, 2310, 2824, 2155, 2216],
            "en-52642": [2301, 2359, 2799, 1985, 1974],
            "en-63136": [4166, 3725, 3868, 4073, 3778],
            "en-72839": [2657, 4702, 2376, 7816, 6031],
            "en-262723": [2510, 2015, 2544, 2535, 2378],
            "en-488005": [920, 733, 908, 823, 808],
            "en-703297": [983, 878, 797, 793, 739],
            "en-17880813": [55, 46, 60, 37, 37],
            "ru-24522": [215, 241, 151, 182, 198],
            "ru-72002": [127, 112, 87, 90, 84],
            "ru-128613": [797, 854, 706, 734, 768],
            "ru-143474": [221, 206, 169, 203, 188],
            "ru-280643": [112, 81, 96, 89, 82],
            "ru-787715": [309, 338, 336, 272, 296],
            "ru-1822889": [137, 253, 160, 144, 131],
            "ru-1919610": [347, 304, 274, 268, 341],
            "ru-5601656": [44, 22, 38, 30, 36],
        }
        raw = (Path(__file__).resolve().parents[1] / "downloads" /
               "dayflare-19-2026-11-23-summary.html").read_bytes()
        report = quiet.build(raw, "nov23-niche")
        self.assertEqual((report["observation_start"], report["observation_end"]),
                         ("2026-10-20", "2026-11-23"))
        self.assertEqual((report["title_histories"], report["daily_observations"]), (19, 665))
        self.assertEqual(report["source_html_sha256"], source.NICHE19_PIN)
        self.assertEqual(report["source"], source.NICHE19_ROUTE)
        self.assertIn("19 selected EN/RU title histories",
                      source.render(source.extract(raw, "nov23-niche")))
        self.assertEqual({row["id"]: row["weeks"] for row in report["rows"]},
                         {"detail-" + key.replace("-", "-wikipedia-"): w
                          for key, w in oracle.items()})
        self.assertEqual([p["eligible"] for p in report["profiles"]], [19]*6 + [16]*6)
        self.assertTrue(all(p["quiet"] == 0 and not p["matches"] for p in report["profiles"]))
        html = quiet.render(report)
        self.assertIn("0 of 19 selected title histories matched", html)
        self.assertEqual(html.count("Activity 6/12"), 3)
        self.assertEqual(html.count("Activity 12/12"), 16)
        for key in source.NICHE19_IDS:
            self.assertIn(source.NICHE19_ROUTE + "#" + key, html)
        csv_text = quiet.render_explained_csv(report)
        records = list(csv.DictReader(StringIO(csv_text)))
        self.assertEqual(len(records), 228)
        self.assertTrue(all(row["matched"] == "0" and row["source"] == source.NICHE19_ROUTE
                            for row in records))
        for args, expected in (([], json.dumps(report, ensure_ascii=False, indent=2) + "\n"),
                               (["--html"], html + "\n"), (["--explained-csv"], csv_text)):
            with patch("sys.argv", ["quiet", "reader.html", "--panel", "nov23-niche", *args]), \
                 patch.object(quiet.Path, "read_bytes", return_value=raw), \
                 patch("sys.stdout", StringIO()) as output:
                quiet.main()
                self.assertEqual(output.getvalue(), expected)
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            quiet.build(raw + b"\n", "nov23-niche")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            quiet.build(raw, "dec03")
        # A re-pinned but incomplete cohort must still fail validation.
        bad = raw.replace(b'id="day-detail-en-wikipedia-10011-2026-10-20"',
                          b'id="removed-day-detail-en-wikipedia-10011-2026-10-20"', 1)
        self.assertNotEqual(bad, raw)
        with patch.object(source, "NICHE19_PIN", sha256(bad).hexdigest()), \
             self.assertRaises(ValueError):
            quiet.build(bad, "nov23-niche")

    def test_dec06_real_weekly_projection(self):
        # Calculation regression from the retained Dec 6 daily tables, not new retrieval.
        weeks = [[546,571,618,477,629], [1510,1615,1384,1358,1453],
                 [296,279,299,275,305], [283,226,262,202,213], [240,276,228,254,227],
                 [70,58,49,50,38], [81,70,71,42,67], [9,17,18,13,16],
                 [61,51,80,70,71], [244,264,262,232,300]]
        profiles = quiet.summarize([{"id": str(i), "weeks": w} for i, w in enumerate(weeks)])
        self.assertEqual([p["eligible"] for p in profiles], [9]*6 + [6]*6)
        self.assertTrue(all(p["quiet"] == 0 and not p["matches"] for p in profiles))

    def test_dec06_cli_and_artifact_source_link(self):
        chunks = []
        for key in sorted(source.DEC06_IDS):
            title = "Синтетическая тема" if "-ru-" in key else "Synthetic title"
            chunks.append(f'<h3 id="heading-{key}">{title}</h3>')
            for i in range(35):
                day = (source.DEC06_START + timedelta(days=i)).isoformat()
                chunks.append(f'<tr id="day-{key}-{day}"><th scope="row">{day}</th><td>1</td></tr>')
        raw = "".join(chunks).encode()
        with patch.object(source, "DEC06_PIN", sha256(raw).hexdigest()):
            report = quiet.build(raw, "dec06-low-volume")
            html = quiet.render(report)
            self.assertEqual(report["daily_observations"], 350)
            self.assertEqual(report["observation_end"], "2026-12-06")
            self.assertIn('href="'+source.DEC06_SOURCE+'"', html)
            self.assertNotIn(source.DEC06_SOURCE+"#", html)
            self.assertIn("Extract edition/index.html", html)
            self.assertIn("not asserted to be published", html)
            self.assertIn("Синтетическая тема", html)
            expected_json = json.dumps(report, ensure_ascii=False, indent=2)
            self.assertIn("Синтетическая тема", expected_json)
            explained = quiet.render_explained_csv(report)
            for args, expected in (([], expected_json + "\n"), (["--html"], html + "\n"),
                                   (["--explained-csv"], explained)):
                argv = ["quiet", "reader.html", "--panel", "dec06-low-volume", *args]
                for encoding in ("utf-8", "cp1252", "ascii"):
                    with self.subTest(args=args, encoding=encoding), \
                         TextIOWrapper(BytesIO(), encoding=encoding, errors="strict") as output, \
                         patch("sys.argv", argv), patch.object(quiet.Path, "read_bytes", return_value=raw), \
                         patch("sys.stdout", output):
                        quiet.main()
                        output.flush()
                        self.assertEqual(output.buffer.getvalue(), expected.encode("utf-8"))
                with patch("sys.argv", argv), patch.object(quiet.Path, "read_bytes", return_value=raw), \
                     patch("sys.stdout", StringIO()) as output:
                    quiet.main()
                    self.assertEqual(output.getvalue(), expected)
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                quiet.build(raw)
        with patch.object(source, "DEC06_PIN", sha256(raw).hexdigest()), \
             patch("sys.argv", ["quiet", "reader.html", "--panel", "dec06-low-volume"]), \
             patch.object(quiet.Path, "read_bytes", return_value=b"wrong"):
            with self.assertRaises(SystemExit) as exc:
                quiet.main()
            self.assertEqual(exc.exception.code, 2)


    def test_quiet_failures_empty_and_strict_boundary(self):
        key = "detail-en-wikipedia-123"
        rows = [{"id": key, "title": "Synthetic <title>", "weeks": [100]*5}]
        html, ids = quiet.render_quiet_failures(rows)
        self.assertEqual(ids, set())
        self.assertIn("No profile passed the quiet gate", html)
        self.assertNotIn("<li>", html)
        rows[0]["weeks"] = [100, 100, 25, 25, 25]
        html, ids = quiet.render_quiet_failures(rows)
        self.assertEqual(ids, {key})
        self.assertEqual(html.count("<li>"), 12)
        self.assertEqual(html.count("Strict increase: 0 requests"), 12)
        self.assertIn("Synthetic &lt;title&gt;", html)
        self.assertNotIn("Synthetic <title>", html)

    def test_dec08_quiet_panel_exact_scope_and_artifact_source(self):
        # Observed weekly totals for RU Cinema, with synthetic daily distribution
        # and synthetic remaining histories. This is not a new provider receipt.
        cinema = "detail-ru-wikipedia-1200"
        weeks = [1102, 1851, 939, 943, 1061]
        counts = [n for w in weeks for n in [w] + [0]*6]
        chunks = []
        for key in sorted(source.DEC08_IDS):
            chunks.append(f'<h3 id="heading-{key}">Synthetic {key}</h3>')
            for i, n in enumerate(counts if key == cinema else [100]*35):
                d = (source.DEC08_START + timedelta(days=i)).isoformat()
                chunks.append(f'<tr id="day-{key}-{d}"><th scope="row">{d}</th><td>{n}</td></tr>')
        raw = "".join(chunks).encode("utf-8")
        with patch.object(source, "DEC08_PIN", sha256(raw).hexdigest()):
            report = quiet.build(raw, "dec08")
            self.assertEqual(report, quiet.build(raw, "dec08"))
            self.assertEqual((report["observation_start"], report["observation_end"]),
                             ("2026-11-04", "2026-12-08"))
            self.assertEqual((report["title_histories"], report["daily_observations"]), (30, 1050))
            self.assertEqual({r["id"] for r in report["rows"]}, source.DEC08_IDS)
            self.assertEqual(next(r["weeks"] for r in report["rows"] if r["id"] == cinema), weeks)
            self.assertEqual([p["eligible"] for p in report["profiles"]], [30]*12)
            self.assertEqual([p["quiet"] for p in report["profiles"]], [0,0,0,0,1,1]*2)
            self.assertTrue(all(not p["matches"] for p in report["profiles"]))
            html = quiet.render(report)
            self.assertEqual(html, quiet.render(report))
            self.assertIn("0 of 30 selected title histories matched", html)
            self.assertIn("Activity 12/12 · Quiet 4/12 · Match 0/12", html)
            self.assertIn("Quiet weeks without recovery", html)
            self.assertIn("1 title histories · 4 title/profile scenarios", html)
            self.assertEqual(html.count('href="#quiet-'+cinema+'"'), 4)
            self.assertEqual(html.count('id="quiet-'+cinema+'"'), 1)
            self.assertEqual(html.count("Recovery floor: -371/8 requests"), 2)
            self.assertEqual(html.count("Recovery floor: -831/2 requests"), 2)
            self.assertNotIn("Strict increase:", html)
            self.assertIn('href="'+source.DEC08_SOURCE+'"', html)
            self.assertIn("Extract historical/index.html", html)
            self.assertNotIn(source.DEC08_SOURCE+"#", html)
            self.assertNotIn("Extract edition/index.html", html)
            explained = quiet.render_explained_csv(report)
            rows = list(csv.DictReader(StringIO(explained)))
            self.assertEqual(len(rows), 360)
            self.assertEqual(len({(r["local_title_id"], r["floor_each_earlier_week"],
                                   r["quiet_max_fraction"], r["recovery_min_fraction"]) for r in rows}), 360)
            self.assertTrue(all(r["source"] == source.DEC08_SOURCE and r["matched"] == "0" for r in rows))
            boundary = next(r for r in rows if r["local_title_id"] == cinema
                            and r["floor_each_earlier_week"] == "100"
                            and r["quiet_max_fraction"] == "3/4"
                            and r["recovery_min_fraction"] == "3/4")
            self.assertEqual(boundary["quiet_ceiling_margin_requests"], "1315/8")
            self.assertEqual(boundary["recovery_floor_margin_requests"], "-371/8")
            self.assertEqual(boundary["failed_constraints"], "recovery_floor")
            for args, expected in (([], json.dumps(report, ensure_ascii=False, indent=2) + "\n"),
                                   (["--html"], html + "\n"), (["--explained-csv"], explained)):
                with patch("sys.argv", ["quiet", "reader.html", "--panel", "dec08", *args]), \
                     patch.object(quiet.Path, "read_bytes", return_value=raw), \
                     patch("sys.stdout", StringIO()) as output:
                    quiet.main()
                    self.assertEqual(output.getvalue(), expected)
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                quiet.build(raw+b"\n", "dec08")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                quiet.build(raw, "dec03")
        bad = raw.replace(b'id="day-detail-ru-wikipedia-1200-2026-11-04"',
                          b'id="removed-day-detail-ru-wikipedia-1200-2026-11-04"', 1)
        with patch.object(source, "DEC08_PIN", sha256(bad).hexdigest()), self.assertRaises(ValueError):
            quiet.build(bad, "dec08")


    def test_dec08_matched_quiet_weekday_explained_csv(self):
        # Observed Cinema counts; all other histories are synthetic.
        cinema = "detail-ru-wikipedia-1200"
        daily = [171,170,127,134,186,160,154,146,134,167,182,166,569,487,
                 146,117,107,147,141,148,133,114,139,134,144,164,124,124,
                 146,150,135,165,171,141,153]
        chunks = []
        for key in sorted(source.DEC08_IDS):
            chunks.append(f'<h3 id="heading-{key}">Synthetic {key}</h3>')
            for i, n in enumerate(daily if key == cinema else [100]*35):
                d = (source.DEC08_START + timedelta(days=i)).isoformat()
                chunks.append(f'<tr id="day-{key}-{d}"><th scope="row">{d}</th><td>{n}</td></tr>')
        raw = "".join(chunks).encode("utf-8")
        with patch.object(source, "DEC08_PIN", sha256(raw).hexdigest()):
            output = quiet.render_weekday_explained_csv(raw, "dec08")
            rows = list(csv.DictReader(StringIO(output)))
            self.assertEqual(len(rows), 2880)
            self.assertEqual(len({(r["local_title_id"], r["omitted_utc_weekday"], r["full_week_floor"],
                                   r["quiet_max_fraction"], r["recovery_min_fraction"]) for r in rows}), 2880)
            self.assertEqual(output, quiet.render_weekday_explained_csv(raw, "dec08"))
            self.assertTrue(all(r["full_week_matched"] == "0" for r in rows))
            switches = [(r["local_title_id"], r["omitted_utc_weekday"], r["full_week_floor"],
                         r["quiet_max_fraction"], r["recovery_min_fraction"]) for r in rows if r["match_changed"] == "1"]
            self.assertEqual(switches, [(cinema, day, floor, "3/4", "3/4")
                                        for day in ("Monday", "Tuesday") for floor in ("20", "100")])
            monday = next(r for r in rows if r["local_title_id"] == cinema
                          and r["omitted_utc_weekday"] == "Monday" and r["full_week_floor"] == "100"
                          and r["quiet_max_fraction"] == "3/4" and r["recovery_min_fraction"] == "3/4")
            self.assertEqual([monday[f"week{i}"] for i in range(1, 6)], ["942","1282","791","819","920"])
            self.assertEqual((monday["effective_floor_requests"], monday["days_per_week"], monday["matched"],
                              monday["recovery_floor_margin_requests"], monday["failed_constraints"]),
                             ("600/7", "6", "1", "86", ""))
            with patch("sys.argv", ["quiet", "reader.html", "--panel", "dec08", "--weekday-explained-csv"]), \
                 patch.object(quiet.Path, "read_bytes", return_value=raw), \
                 patch("sys.stdout", StringIO()) as stdout:
                quiet.main()
                self.assertEqual(stdout.getvalue(), output)
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                quiet.render_weekday_explained_csv(raw + b"\n", "dec08")
            titles = {r["id"]: r["title"] for r in quiet.build(raw, "dec08")["rows"]}
            html = quiet.render_weekday_switch_html(output, titles)
            self.assertEqual(html, quiet.render_weekday_switch_html(output, titles))
            self.assertIn("4 changed scenarios across 1 of 30 title histories", html)
            self.assertIn("2,880 scenarios evaluated", html)
            self.assertEqual(html.count("<section>"), 4)
            self.assertEqual(html.count("<caption>Exact signed margins (requests)</caption>"), 4)
            self.assertIn("942 / 1282 / 791 / 819 / 920", html)
            self.assertIn("<td>86</td>", html)
            self.assertIn("not observed returns", html)
            self.assertIn("not a Pages publication", html)
            self.assertIn('lang="ru"', html)
            self.assertNotIn("<script", html)
            with patch("sys.argv", ["quiet", "reader.html", "--panel", "dec08", "--weekday-html"]), \
                 patch.object(quiet.Path, "read_bytes", return_value=raw), \
                 patch("sys.stdout", StringIO()) as stdout:
                quiet.main()
                self.assertEqual(stdout.getvalue(), html + "\n")
            baseline_only = "\n".join(line for line in output.splitlines()
                                        if line.startswith("method,") or ",none,7," in line) + "\n"
            with self.assertRaisesRegex(ValueError, "incomplete weekday decision report"):
                quiet.render_weekday_switch_html(baseline_only, titles)
            lines = output.splitlines(keepends=True)
            with self.assertRaisesRegex(ValueError, "duplicate weekday decision scenario"):
                quiet.render_weekday_switch_html(output + lines[1], titles)
            columns = list(csv.DictReader(StringIO(output)).fieldnames)
            for field, value, error in (
                ("match_changed", "1", "inconsistent weekday decision flags"),
                ("full_week_matched", "1", "inconsistent weekday decision flags"),
                ("days_per_week", "6", "invalid weekday decision flags or duration"),
                ("observation_end", "2026-12-09", "inconsistent weekday decision report metadata"),
            ):
                corrupted = [line[:] for line in list(csv.reader(StringIO(output)))]
                corrupted[1][columns.index(field)] = value
                buf = StringIO(newline="")
                csv.writer(buf, lineterminator="\n").writerows(corrupted)
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, error):
                    quiet.render_weekday_switch_html(buf.getvalue(), titles)
            with self.assertRaisesRegex(ValueError, "incomplete weekday decision report"):
                quiet.render_weekday_switch_html(output, {k: v for k, v in titles.items() if k != cinema})
            # A real zero-switch control must contain every omission, not just baselines.
            import re
            flat = re.sub(rb"<td>[0-9]+</td>", b"<td>100</td>", raw)
            with patch.object(source, "DEC08_PIN", sha256(flat).hexdigest()):
                no_switch = quiet.render_weekday_explained_csv(flat, "dec08")
                flat_titles = {r["id"]: r["title"] for r in quiet.build(flat, "dec08")["rows"]}
                self.assertEqual(len(list(csv.DictReader(StringIO(no_switch)))), 2880)
                empty_html = quiet.render_weekday_switch_html(no_switch, flat_titles)
                self.assertIn("No decision changed", empty_html)
                self.assertIn("2,880 scenarios evaluated", empty_html)
                self.assertNotIn("<section>", empty_html)
            with self.assertRaisesRegex(ValueError, "requires the dec08 panel"):
                quiet.render_weekday_explained_csv(raw, "dec03")
        bad = raw.replace(b'id="day-detail-ru-wikipedia-1200-2026-11-04"',
                          b'id="removed-day-detail-ru-wikipedia-1200-2026-11-04"', 1)
        with patch.object(source, "DEC08_PIN", sha256(bad).hexdigest()), self.assertRaises(ValueError):
            quiet.render_weekday_explained_csv(bad, "dec08")


    def test_dec14_quiet_full_week_panel(self):
        # Weekly totals independently extracted from the accepted Dec 14 reader.
        # The daily distribution below is synthetic, not a new provider receipt.
        totals = {
            "en-3921": [14795,14894,14352,14978,14555],
            "en-4650": [31993,30875,27796,31881,27411],
            "en-5134": [26859,27622,23094,32844,41736],
            "en-5363": [16037,16975,14277,16494,16658],
            "en-5973": [706,496,682,602,514],
            "en-18839": [16166,17576,13507,16861,16791],
            "en-25202": [13735,12780,12904,14167,12615],
            "en-155311": [13147,12682,12259,13589,13866],
            "en-23713433": [5046,5164,6063,5074,5316],
            "en-23976719": [7658,7342,7262,7039,6801],
            "ru-463": [1507,1269,1423,1491,1396],
            "ru-1200": [1518,1293,952,1032,1025],
            "ru-4665": [1372,1314,1501,1587,2232],
            "ru-6269": [3942,3496,3426,3731,3636],
            "ru-7638": [2150,2037,1634,1542,1547],
            "ru-7963": [3451,3595,3672,3469,3674],
            "ru-8474": [6143,5741,5934,7481,6432],
            "ru-10646": [3611,3769,4465,4770,6132],
            "ru-30265": [2853,3725,3984,4169,3873],
            "ru-50260": [1094,1057,1034,966,941],
        }
        expected = {"detail-" + key.replace("-", "-wikipedia-"): w
                    for key, w in totals.items()}
        self.assertEqual(set(expected), source.DEC14_IDS)
        self.assertEqual(source.DEC14_PIN,
                         "297688ba0c1efc01b08eb1e42ed139a1ca38604eee1671e87a1fb1a11d682b35")
        cinema = "detail-ru-wikipedia-1200"
        chunks = []
        for key, weeks in sorted(expected.items()):
            title = "Кинематограф" if key == cinema else "Synthetic " + key
            chunks.append(f'<h3 id="heading-{key}">{title}</h3>')
            daily = [n for w in weeks for n in [w] + [0]*6]
            for i, n in enumerate(daily):
                day = (source.DEC14_START + timedelta(days=i)).isoformat()
                chunks.append(f'<tr id="day-{key}-{day}"><th scope="row">{day}</th><td>{n}</td></tr>')
        raw = "".join(chunks).encode("utf-8")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            quiet.build(raw, "dec14")
        with patch.object(source, "DEC14_PIN", sha256(raw).hexdigest()):
            report = quiet.build(raw, "dec14")
            self.assertEqual((report["observation_start"], report["observation_end"]),
                             ("2026-11-10", "2026-12-14"))
            self.assertEqual((report["title_histories"], report["daily_observations"]), (20, 700))
            self.assertEqual({r["id"]: r["weeks"] for r in report["rows"]}, expected)
            self.assertEqual([p["eligible"] for p in report["profiles"]], [20]*12)
            self.assertEqual([p["quiet"] for p in report["profiles"]], [0,0,0,0,1,1]*2)
            self.assertTrue(all(not p["matches"] for p in report["profiles"]))
            html = quiet.render(report)
            self.assertEqual(html, quiet.render(report))
            self.assertIn("0 of 20 selected title histories matched", html)
            self.assertIn("1 title histories · 4 title/profile scenarios", html)
            self.assertEqual(html.count('href="#quiet-'+cinema+'"'), 4)
            self.assertEqual(html.count('id="quiet-'+cinema+'" tabindex="-1"'), 1)
            self.assertIn("Strict increase: -7 requests; Recovery floor: -233/8 requests", html)
            self.assertNotIn("Retained source archive", html)
            for key in expected:
                self.assertIn(source.DEC14_ROUTE + "#" + key, html)
            explained = quiet.render_explained_csv(report)
            self.assertEqual(explained, quiet.render_explained_csv(report))
            records = list(csv.DictReader(StringIO(explained)))
            self.assertEqual(len(records), 240)
            self.assertEqual(len({(r["local_title_id"], r["floor_each_earlier_week"],
                                   r["quiet_max_fraction"], r["recovery_min_fraction"])
                                  for r in records}), 240)
            self.assertTrue(all(r["matched"] == "0" and r["source"] == source.DEC14_ROUTE
                                for r in records))
            picked = [r for r in records if r["local_title_id"] == cinema
                      and r["quiet_max_fraction"] == r["recovery_min_fraction"] == "3/4"]
            self.assertEqual(len(picked), 2)
            self.assertTrue(all(r["quiet_ceiling_margin_requests"] == "177/8"
                                and r["strict_increase_margin_requests"] == "-7"
                                and r["recovery_floor_margin_requests"] == "-233/8"
                                and r["failed_constraints"] == "strict_increase|recovery_floor"
                                for r in picked))
            for args, result in (([], json.dumps(report, ensure_ascii=False, indent=2) + "\n"),
                                 (["--html"], html + "\n"), (["--explained-csv"], explained)):
                with patch("sys.argv", ["quiet", "reader.html", "--panel", "dec14", *args]), \
                     patch.object(quiet.Path, "read_bytes", return_value=raw), \
                     patch("sys.stdout", StringIO()) as output:
                    quiet.main()
                    self.assertEqual(output.getvalue(), result)
            with self.assertRaisesRegex(ValueError, "requires the dec08 panel"):
                quiet.render_weekday_explained_csv(raw, "dec14")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                quiet.build(raw, "dec08")
        incomplete = "".join(chunks[:-1]).encode("utf-8")
        with patch.object(source, "DEC14_PIN", sha256(incomplete).hexdigest()):
            with self.assertRaisesRegex(ValueError, "incomplete daily table"):
                quiet.build(incomplete, "dec14")


    def test_dec25_quiet_full_week_staged_panel(self):
        # Observed weekly totals from the retained one-request CSV (SHA-256
        # 5ee0b1f7be9cae7b6d37615d9b4a583b739cd3e8984288d35868d6035cedee4d).
        # Daily allocation here is synthetic: this tests the CLI and arithmetic,
        # not retrieval or reproduction of the original staged HTML bytes.
        totals = {
            "en-155311": [12389,12675,14269,13767,14347],
            "en-18839": [12989,16342,16971,25372,14018],
            "en-23713433": [6223,5001,5336,4638,4083],
            "en-23976719": [7188,7132,7000,7004,7017],
            "en-25202": [12556,13746,13588,11474,9544],
            "en-3921": [13718,15598,14323,14872,12506],
            "en-4650": [28440,30237,31087,24743,25250],
            "en-5134": [21510,29103,41155,55823,37592],
            "en-5363": [14138,16384,16368,15932,11075],
            "en-5973": [698,633,481,515,572],
            "ru-10646": [4067,4771,5710,5346,4283],
            "ru-1200": [956,987,1058,976,873],
            "ru-30265": [3825,4184,3938,3918,3011],
            "ru-463": [1291,1583,1456,1321,1053],
            "ru-4665": [1530,1407,1716,2199,1274],
            "ru-50260": [990,986,937,921,779],
            "ru-6269": [3269,3777,3708,3281,3008],
            "ru-7638": [1812,1546,1496,1428,1238],
            "ru-7963": [3552,3545,3751,3369,2289],
            "ru-8474": [5841,6987,6799,6013,4649],
        }
        expected = {"detail-" + key.replace("-", "-wikipedia-"): w
                    for key, w in totals.items()}
        self.assertEqual(set(expected), source.DEC25_IDS)
        self.assertEqual(source.DEC25_PIN,
                         "bb0fec9cc9501b956f30bd0209ce2852b0c64068e6f09436ebae180dc4c82507")

        def fixture(weekly):
            chunks = []
            for key, weeks in sorted(weekly.items()):
                chunks.append(f'<h3 id="heading-{key}">Synthetic {key}</h3>')
                for i, n in enumerate(n for w in weeks for n in [w] + [0]*6):
                    day = (source.DEC25_START + timedelta(days=i)).isoformat()
                    chunks.append(f'<tr id="day-{key}-{day}"><th scope="row">{day}</th><td>{n}</td></tr>')
            return "".join(chunks).encode("utf-8")

        raw = fixture(expected)
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            quiet.build(raw, "dec25")
        with patch.object(source, "DEC25_PIN", sha256(raw).hexdigest()):
            report = quiet.build(raw, "dec25")
            self.assertEqual((report["observation_start"], report["observation_end"]),
                             ("2026-11-21", "2026-12-25"))
            self.assertEqual((report["title_histories"], report["daily_observations"]), (20, 700))
            self.assertEqual({r["id"]: r["weeks"] for r in report["rows"]}, expected)
            self.assertTrue(all(p["eligible"] == 20 and p["quiet"] == 0 and not p["matches"]
                                for p in report["profiles"]))
            html = quiet.render(report)
            self.assertEqual(html, quiet.render(report))
            self.assertIn("0 of 20 selected title histories matched", html)
            self.assertIn("No profile passed the quiet gate and then failed recovery.", html)
            self.assertIn(source.DEC25_MEMBER, html)
            self.assertIn('href="' + source.DEC25_SOURCE + '"', html)
            self.assertNotIn(source.DEC25_SOURCE + "#", html)
            self.assertIn("This edition is not asserted to be published.", html)
            explained = quiet.render_explained_csv(report)
            self.assertEqual(explained, quiet.render_explained_csv(report))
            records = list(csv.DictReader(StringIO(explained)))
            self.assertEqual(len(records), 240)
            self.assertEqual(len({(r["local_title_id"], r["floor_each_earlier_week"],
                                   r["quiet_max_fraction"], r["recovery_min_fraction"])
                                  for r in records}), 240)
            self.assertTrue(all(r["matched"] == "0" and r["source"] == source.DEC25_SOURCE
                                and "quiet_ceiling" in r["failed_constraints"] for r in records))
            for args, result in (([], json.dumps(report, ensure_ascii=False, indent=2) + "\n"),
                                 (["--html"], html + "\n"), (["--explained-csv"], explained)):
                with patch("sys.argv", ["quiet", "reader.html", "--panel", "dec25", *args]), \
                     patch.object(quiet.Path, "read_bytes", return_value=raw), \
                     patch("sys.stdout", StringIO()) as output:
                    quiet.main()
                    self.assertEqual(output.getvalue(), result)
            with self.assertRaisesRegex(ValueError, "requires the dec08 panel"):
                quiet.render_weekday_explained_csv(raw, "dec25")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                quiet.build(raw, "dec14")
        incomplete = raw[:raw.rfind(b'<tr id="day-')]
        with patch.object(source, "DEC25_PIN", sha256(incomplete).hexdigest()):
            with self.assertRaisesRegex(ValueError, "incomplete daily table"):
                quiet.build(incomplete, "dec25")

        # Separate synthetic positive and strict-increase failure controls.
        positive = "detail-en-wikipedia-3921"
        failure = "detail-ru-wikipedia-1200"
        changed = {**expected, positive: [100,100,30,30,100],
                   failure: [100,100,75,75,75]}
        control = fixture(changed)
        with patch.object(source, "DEC25_PIN", sha256(control).hexdigest()):
            report = quiet.build(control, "dec25")
            html = quiet.render(report)
            self.assertIn("1 of 20 selected title histories matched", html)
            self.assertIn("1 title histories · 4 title/profile scenarios", html)
            self.assertEqual(html.count('id="quiet-'+positive+'" tabindex="-1"'), 1)
            self.assertEqual(html.count('id="quiet-'+failure+'" tabindex="-1"'), 1)
            self.assertEqual(html.count('href="#quiet-'+positive+'"'), 8)
            self.assertEqual(html.count('href="#quiet-'+failure+'"'), 4)
            self.assertIn("Strict increase: 0 requests", html)
            self.assertNotIn(source.DEC25_SOURCE + "#", html)



class QuietOutputTests(unittest.TestCase):
    def test_all_modes_atomic_output_and_stdout_parity(self):
        report = {"rows": [{"id": "detail-ru-wikipedia-1200", "title": "Тест"}]}
        cases = (
            ([], "dec25", json.dumps(report, ensure_ascii=False, indent=2) + "\n"),
            (["--html"], "dec25", "<p>Тест</p>\n"),
            (["--explained-csv"], "dec25", "CSV,Тест\n"),
            (["--weekday-explained-csv"], "dec08", "Weekday,Тест\n"),
            (["--weekday-html"], "dec08", "<p>День</p>\n"),
        )
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            reader = root / "reader.html"
            reader.write_bytes(b"pinned reader")
            with patch.object(quiet, "build", return_value=report), \
                 patch.object(quiet, "render", return_value="<p>Тест</p>"), \
                 patch.object(quiet, "render_explained_csv", return_value="CSV,Тест\n"), \
                 patch.object(quiet, "render_weekday_explained_csv", return_value="Weekday,Тест\n"), \
                 patch.object(quiet, "render_weekday_switch_html", return_value="<p>День</p>"):
                for index, (flags, panel, payload) in enumerate(cases):
                    with self.subTest(flags=flags):
                        out = root / f"report-{index}"
                        args = [str(reader), "--panel", panel, *flags]
                        stdout = SimpleNamespace(buffer=BytesIO())
                        with patch.object(quiet.sys, "stdout", stdout):
                            quiet.main(args)
                            quiet.main([*args, "--output", str(out)])
                        self.assertEqual(stdout.buffer.getvalue(), payload.encode("utf-8"))
                        self.assertEqual(out.read_bytes(), stdout.buffer.getvalue())
                        self.assertEqual(list(root.glob(".dayflare-weekly-*")), [])

    def test_output_rejection_preserves_destination_and_cleans_temp(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            reader = root / "reader.html"
            reader.write_bytes(b"wrong reader")
            out = root / "report.html"
            args = [str(reader), "--html", "--output", str(out)]
            with patch.object(quiet.sys, "stderr", StringIO()):
                # Real source validation rejects unpinned bytes.
                with self.assertRaises(SystemExit) as exc:
                    quiet.main(args)
                self.assertEqual(exc.exception.code, 2)
                self.assertFalse(out.exists())
                with patch.object(quiet, "build", return_value={}), \
                     patch.object(quiet, "render", side_effect=ValueError("render rejected")):
                    with self.assertRaises(SystemExit) as exc:
                        quiet.main(args)
                    self.assertEqual(exc.exception.code, 2)
                self.assertFalse(out.exists())
                with patch.object(quiet, "build", return_value={}), \
                     patch.object(quiet, "render", return_value="<p>Complete</p>"):
                    with patch("tools.m1_30_signal_csv.os.link", side_effect=OSError("link failed")):
                        with self.assertRaises(SystemExit) as exc:
                            quiet.main(args)
                        self.assertEqual(exc.exception.code, 2)
                    self.assertFalse(out.exists())
                    out.write_bytes(b"keep me")
                    with self.assertRaises(SystemExit) as exc:
                        quiet.main(args)
                    self.assertEqual(exc.exception.code, 2)
                    self.assertEqual(out.read_bytes(), b"keep me")
            self.assertEqual(list(root.glob(".dayflare-weekly-*")), [])


if __name__ == "__main__":
    unittest.main()
