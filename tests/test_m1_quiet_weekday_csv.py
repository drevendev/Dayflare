"""Synthetic CSV export controls; no new upstream evidence."""
import csv
from itertools import product
import json
from io import StringIO
import unittest
from unittest.mock import patch
import sys
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from tools import m1_quiet_weekday as weekday

PROFILES = tuple(product((20, 100), (1, 2, 3), (3, 4)))


def fixture():
    metadata = dict(method=weekday.METHOD, profile_method="quiet-recovery-sensitivity-v1",
                    observation_start="2024-07-22", observation_end="2024-08-25",
                    provenance="synthetic_injected_not_upstream_evidence",
                    source_zip_sha256="0"*64, source_report_sha256="1"*64,
                    scope="Synthetic — not evidence; six observed days without imputation.")
    daily = [n for w in (100, 100, 50, 50, 80) for n in ([w]+[0]*6)]
    metadata["rows"] = [{"id": "synthetic", "variants": weekday.variants(daily, PROFILES)}]
    return metadata


class QuietWeekdayCSVTests(unittest.TestCase):
    def test_exact_scenarios_and_metadata(self):
        report = fixture()
        rows = list(csv.DictReader(StringIO(weekday.render_csv(report, PROFILES))))
        self.assertEqual(len(rows), 96)
        self.assertEqual(len({(r["title_query_id"], r["variant"], r["full_week_floor"],
                               r["quiet_max_numerator"], r["recovery_min_numerator"]) for r in rows}), 96)
        self.assertEqual(list(dict.fromkeys(r["variant"] for r in rows)), ["full", *weekday.DAYS])
        for row in rows:
            floor, q, r = (int(row[key]) for key in ("full_week_floor", "quiet_max_numerator",
                                                    "recovery_min_numerator"))
            variant = report["rows"][0]["variants"][row["variant"]]
            days = 7 if row["variant"] == "full" else 6
            self.assertEqual(int(row["days_per_week"]), days)
            self.assertEqual([int(row[f"week{i}"]) for i in range(1, 6)], variant["counts"])
            self.assertEqual(int(row["matched"]), int([floor, q, r] in variant["matched"]))
            self.assertEqual(int(row["effective_floor_numerator"]), floor*days)
            self.assertEqual(row["effective_floor_denominator"], "7")
            self.assertEqual(row["fraction_denominator"], "4")
            for key, value in report.items():
                if key != "rows":
                    self.assertEqual(row[key], value)
        self.assertIn("1", {r["matched"] for r in rows})
        self.assertIn("0", {r["matched"] for r in rows})

    def test_deterministic_after_json_roundtrip(self):
        report = fixture()
        self.assertEqual(weekday.render_csv(report, PROFILES),
                         weekday.render_csv(json.loads(json.dumps(report, sort_keys=True)), PROFILES))

    def test_missing_variant_is_not_zero(self):
        report = fixture()
        del report["rows"][0]["variants"]["Mon"]
        with self.assertRaises(KeyError):
            weekday.render_csv(report, PROFILES)

    def test_cli_default_json_and_csv_dispatch(self):
        # Use the actual, possibly already imported modules. Replacing sys.modules
        # alone does not replace submodule attributes on the parent package.
        from tools import m1_quiet_historical as historical
        from tools import m1_quiet_sensitivity as quiet

        report = fixture()
        self.assertEqual(quiet.PROFILES, PROFILES)
        expected_json = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        self.assertEqual(historical.encode(report), expected_json.encode("utf-8"))
        with TemporaryDirectory() as tmp:
            archive = Path(tmp)/"test.zip"
            raw = b"synthetic dispatch only"
            archive.write_bytes(raw)
            # Archive validation is covered by the existing build tests.
            with patch.object(weekday, "build", return_value=report) as build:
                for flags, expected in (([], expected_json),
                                        (["--format", "json"], expected_json),
                                        (["--format", "csv"], weekday.render_csv(report, quiet.PROFILES))):
                    with patch.object(sys, "argv", ["weekday", str(archive), *flags]), \
                            redirect_stdout(StringIO()) as stdout:
                        weekday.main()
                    self.assertEqual(stdout.getvalue(), expected)
                self.assertEqual(build.call_count, 3)
                for call in build.call_args_list:
                    self.assertEqual(call.args, (raw,))
                    self.assertEqual(call.kwargs, {})
