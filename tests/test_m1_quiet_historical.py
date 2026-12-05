"""Injected synthetic controls, not historical measurements."""
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import m1_quiet_historical as historical
from tools import rolling_pageview_source as transport


def fixture():
    bodies = {}
    for key, project, title in historical.PANEL:
        # Only the season query is a synthetic return; all others are steady.
        weeks = [100, 100, 30, 30, 100] if key == "en-f1-season" else [100]*5
        counts = [n for n in weeks for _ in range(7)]
        rows = [dict(project=project, article=title.replace(" ", "_"), access="all-access",
                     agent="user", granularity="daily",
                     timestamp=f"{historical.START+timedelta(days=i):%Y%m%d}00", views=n)
                for i, n in enumerate(counts)]
        bodies[key] = json.dumps({"items": rows}).encode()
    return bodies


class QuietHistoricalTests(unittest.TestCase):
    def test_fixed_panel_and_synthetic_match(self):
        self.assertEqual(historical.START.isoformat(), "2024-07-22")
        self.assertEqual(historical.END.isoformat(), "2024-08-25")
        result = historical.report(fixture())
        self.assertEqual(result["daily_observations"], 175)
        self.assertEqual(len(result["profiles"]), 12)
        self.assertEqual(result["matched_title_queries"], ["en-f1-season"])
        self.assertEqual(sum(bool(p["matches"]) for p in result["profiles"]), 8)
        self.assertIn("No historical page-ID continuity", result["scope"])
        self.assertEqual(historical.encode(result), historical.encode(historical.report(fixture())))

    def test_incomplete_or_wrong_filters_fail(self):
        for defect in ("missing", "agent", "date", "title"):
            bodies = fixture()
            doc = json.loads(bodies["en-f1-season"])
            if defect == "missing":
                doc["items"].pop()
            else:
                field, value = {"agent": ("agent", "spider"), "date": ("timestamp", "2024072300"),
                                "title": ("article", "Other")}[defect]
                doc["items"][0][field] = value
            bodies["en-f1-season"] = json.dumps(doc).encode()
            with self.subTest(defect=defect), self.assertRaises(ValueError):
                historical.report(bodies)

    def test_collect_replay_tamper_and_failed_collection(self):
        bodies = fixture()
        expected = {transport.endpoint(project, title, historical.START, historical.END): key
                    for key, project, title in historical.PANEL}
        calls, pauses = [], []
        def fetch(url):
            calls.append(url)
            raw = bodies[expected[url]]
            return transport.FetchResult(200, raw, len(raw), transport.sha(raw), "identity")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "ok"
            result = historical.collect(out, fetch=fetch, pause=pauses.append)
            self.assertEqual(calls, list(expected))
            self.assertEqual(pauses, [transport.MIN_SPACING_SECONDS]*4)
            self.assertEqual(result, historical.verify(out))
            self.assertEqual(json.loads((out/"receipt.json").read_bytes())["provenance"],
                             "synthetic_injected_not_upstream_evidence")
            with self.assertRaises(ValueError):
                historical.collect(out, fetch=lambda _: self.fail("unexpected fetch"))
            (out/"report.json").write_bytes(b"{}")
            with self.assertRaises(ValueError):
                historical.verify(out)
            (out/"report.json").write_bytes(historical.encode(result))
            (out/"raw"/"en-f1-season.json").write_bytes(b"{}")
            with self.assertRaises(ValueError):
                historical.verify(out)
            def failed(url):
                good = fetch(url)
                return transport.FetchResult(503, good.body, good.wire_bytes, good.wire_sha256, "identity")
            with self.assertRaises(ValueError):
                historical.collect(root/"bad", fetch=failed, pause=lambda _: None)
            self.assertFalse((root/"bad").exists())


    def test_late_empty_destination_is_not_replaced(self):
        bodies = fixture()
        expected = {transport.endpoint(project, title, historical.START, historical.END): key
                    for key, project, title in historical.PANEL}

        def fetch(url):
            raw = bodies[expected[url]]
            return transport.FetchResult(200, raw, len(raw), transport.sha(raw), "identity")

        publish = transport._atomic_new_dir
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "late"
            observed = []

            def competing_writer(stage, destination):
                self.assertEqual(destination, out)
                self.assertFalse(destination.exists())
                destination.mkdir()
                observed.append(destination.stat().st_ino)
                publish(stage, destination)

            with patch.object(transport, "_atomic_new_dir", side_effect=competing_writer):
                with self.assertRaises(FileExistsError):
                    historical.collect(out, fetch=fetch, pause=lambda _: None)
            self.assertEqual(len(observed), 1)
            self.assertEqual(out.stat().st_ino, observed[0])
            self.assertEqual(list(out.iterdir()), [])
            self.assertEqual(list(root.iterdir()), [out])

            absent = root / "absent"
            self.assertEqual(historical.collect(absent, fetch=fetch, pause=lambda _: None),
                             historical.verify(absent))


if __name__ == "__main__":
    unittest.main()
