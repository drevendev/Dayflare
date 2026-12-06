"""Synthetic controls for the separate weekday perturbation, not upstream evidence."""
from itertools import product
import unittest

from tools import m1_quiet_weekday as weekday

PROFILES = tuple(product((20, 100), (1, 2, 3), (3, 4)))


class QuietWeekdayTests(unittest.TestCase):
    def test_calendar_and_constant_series(self):
        values = list(range(35))
        result = weekday.variants(values, PROFILES)
        self.assertEqual(list(result), ["full", *weekday.DAYS])
        self.assertEqual(result["Mon"]["counts"], [sum(range(i+1, i+7)) for i in range(0, 35, 7)])
        self.assertEqual(weekday.variants([1]*35, PROFILES)["Sun"]["counts"], [6]*5)

    def test_strict_counts_and_unsafe_sum(self):
        for values in ([0]*34, [0]*36, [True]*35, [-1]*35, [2**53-1]*35):
            with self.subTest(values=values), self.assertRaises(ValueError):
                weekday.variants(values, PROFILES)

    def test_floor_and_recovery_boundaries(self):
        # Six observed days; 18 meets the scaled floor 120/7, 17 does not.
        for earlier, expected in ((18, True), (17, False)):
            daily = [n for w in (earlier, 18, 8, 8, 14) for n in ([w]+[0]*6)]
            self.assertEqual([20, 2, 3] in weekday.variants(daily, PROFILES)["Sun"]["matched"], expected)
        for latest, expected in ((75, False), (76, True)):
            daily = [n for w in (100, 100, 75, 75, latest) for n in ([w]+[0]*6)]
            self.assertEqual([20, 3, 3] in weekday.variants(daily, PROFILES)["full"]["matched"], expected)

    def test_independent_integer_oracle(self):
        for w in product((0, 17, 18, 20, 75, 100), repeat=5):
            daily = [n for v in w for n in ([v]+[0]*6)]
            result = weekday.variants(daily, PROFILES)
            for name, k in (("full", 7), ("Sun", 6)):
                expected = [[f, q, r] for f, q, r in PROFILES if min(w[:2])*7 >= f*k
                            and 8*max(w[2:4]) <= q*sum(w[:2]) and w[4] > max(w[2:4])
                            and 8*w[4] >= r*sum(w[:2])]
                self.assertEqual(result[name]["matched"], expected)

    def test_canonical_full_window_agrees(self):
        from tools import m1_quiet_sensitivity as quiet
        self.assertEqual(PROFILES, quiet.PROFILES)
        for weekly in ([6322, 4970, 3632, 3710, 4475], [0]*5, [20, 20, 5, 5, 15]):
            daily = [n for w in weekly for n in ([w]+[0]*6)]
            expected = [list(p) for p in quiet.PROFILES if quiet.assess(weekly, p)["matched"]]
            self.assertEqual(weekday.variants(daily, quiet.PROFILES)["full"]["matched"], expected)

    def test_reject_unpinned_zip(self):
        for raw in (b"", b"x"*weekday.ZIP_SIZE):
            with self.assertRaisesRegex(ValueError, "ZIP mismatch"):
                weekday.build(raw)

    def test_synthetic_archive_positive_path(self):
        from hashlib import sha256
        from io import BytesIO
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from zipfile import ZipFile
        from tools import m1_quiet_historical as historical
        from tools import rolling_pageview_source as transport
        from test_m1_quiet_historical import fixture

        bodies = fixture()
        keys = {transport.endpoint(project, title, historical.START, historical.END): key
                for key, project, title in historical.PANEL}

        def fetch(url):
            raw = bodies[keys[url]]
            return transport.FetchResult(200, raw, len(raw), transport.sha(raw), "identity")

        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "bundle"
            historical.collect(root, fetch=fetch, pause=lambda _: None)
            buffer = BytesIO()
            with ZipFile(buffer, "w") as archive:
                for path in sorted(root.rglob("*.json")):
                    archive.write(path, path.relative_to(root).as_posix())
            raw = buffer.getvalue()
        # Only the test can substitute the synthetic ZIP's pins.
        with patch.object(weekday, "ZIP_SHA", sha256(raw).hexdigest()), patch.object(weekday, "ZIP_SIZE", len(raw)):
            result = weekday.build(raw)
            self.assertEqual(result, weekday.build(raw))
        self.assertEqual(result["provenance"], "synthetic_injected_not_upstream_evidence")
        self.assertEqual(result["observation_start"], "2024-07-22")
        self.assertEqual(len(result["rows"]), 5)
        self.assertEqual(len(result["rows"][0]["variants"]["full"]["matched"]), 8)
        self.assertTrue(all(not row["variants"]["full"]["matched"] for row in result["rows"][1:]))
