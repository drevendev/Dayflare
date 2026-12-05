"""Synthetic controls: no historical observations are implied."""
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import m1_season_window as season
from tools import rolling_pageview_source as transport


class SeasonWindowTests(unittest.TestCase):
    def inputs(self):
        current = {(p, i): [10]*28 + [20]*7 for p, i, _ in season.PAGES}
        older = {(p, i, o): [5]*35 for p, i, _ in season.PAGES for o in (104, 52)}
        return current, older

    def test_exact_weekday_aligned_windows(self):
        for offset, start, end in [(104, "2024-10-30", "2024-12-03"),
                                   (52, "2025-10-29", "2025-12-02"),
                                   (0, "2026-10-28", "2026-12-01")]:
            a, b = season.window(offset)
            self.assertEqual((a.isoformat(), b.isoformat()), (start, end))
            self.assertEqual(a.weekday(), 2)
            self.assertEqual((b-a).days, 34)
        with self.assertRaises(ValueError):
            season.window(53)

    def test_exact_summary_and_missing(self):
        current, older = self.inputs()
        report = season.compare(current, older)
        self.assertEqual(len(report["rows"]), 4)
        w = report["rows"][0]["windows"][-1]
        self.assertEqual((w["latest"], w["prior_median_exact"], w["median_delta_exact"],
                          w["relative_lift_exact"]), (140, "70", "70", "1"))
        self.assertIsNone(season.summarize([0]*28 + [1]*7)["relative_lift_exact"])
        self.assertEqual(season.render(report), season.render(season.compare(current, older)))
        self.assertIn("Historical page-ID continuity", season.render(report))
        for bad in ([1]*34, [1]*34+[True], [1]*34+[-1]):
            with self.assertRaises(ValueError):
                season.summarize(bad)
        older.pop(next(iter(older)))
        with self.assertRaises(ValueError):
            season.compare(current, older)

    def test_bad_pin_before_requests(self):
        with TemporaryDirectory() as tmp:
            reader = Path(tmp)/"reader.html"
            reader.write_text("synthetic")
            with self.assertRaises(ValueError):
                season.collect(reader, Path(tmp)/"out", fetch=lambda _: self.fail("unexpected fetch"))
            self.assertFalse((Path(tmp)/"out").exists())

    def test_collect_retains_eight_exact_bodies_and_fails_closed(self):
        current, _ = self.inputs()
        requests = []
        def fetch(url):
            from datetime import timedelta
            for p, i, title in season.PAGES:
                for offset in (104, 52):
                    start, end = season.window(offset)
                    if url == transport.endpoint(p, title, start, end):
                        requests.append(url)
                        rows = [dict(project=p, article=title.replace(" ", "_"), access="all-access",
                                     agent="user", granularity="daily",
                                     timestamp=f"{start+timedelta(days=j):%Y%m%d}00", views=5)
                                for j in range(35)]
                        raw = json.dumps({"items": rows}).encode()
                        return transport.FetchResult(200, raw, len(raw), sha256(raw).hexdigest(), "identity")
            self.fail("unexpected URL")
        with TemporaryDirectory() as tmp, patch.object(season, "current_counts", return_value=current):
            root = Path(tmp)
            reader = root/"reader.html"
            reader.write_text("synthetic")
            receipt = season.collect(reader, root/"ok", fetch=fetch, pause=lambda _: None)
            self.assertEqual(len(set(requests)), 8)
            self.assertEqual(receipt["historical_days"], 280)
            for s in receipt["sources"]:
                self.assertEqual(sha256((root/"ok"/s["file"]).read_bytes()).hexdigest(), s["body_sha256"])
            for name, digest in receipt["outputs"].items():
                self.assertEqual(sha256((root/"ok"/name).read_bytes()).hexdigest(), digest)
            def missing(url):
                good = fetch(url)
                doc = json.loads(good.body)
                doc["items"].pop()
                raw = json.dumps(doc).encode()
                return transport.FetchResult(200, raw, len(raw), sha256(raw).hexdigest(), "identity")
            with self.assertRaises(ValueError):
                season.collect(reader, root/"bad", fetch=missing, pause=lambda _: None)
            self.assertFalse((root/"bad").exists())


if __name__ == "__main__":
    unittest.main()
