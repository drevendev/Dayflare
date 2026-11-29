"""D02 descriptive leave-one-prior-week-out report; not a lifecycle classifier."""
from __future__ import annotations

import argparse
import csv
from fractions import Fraction
from hashlib import sha1, sha256
from io import StringIO
import json
from pathlib import Path

from .m1_30_signal_csv import signals

ROOT = Path(__file__).resolve().parents[1]
VERSION = "leave-one-prior-week-out-v1"
PANELS = {
    "10": ("downloads/dayflare-10-2026-11-24-weekly-signals.csv",
           "fb61bbc73db7b620d3c730474d3fb64596a12f20", 10, "2026-10-21", "2026-11-24"),
    "19": ("downloads/dayflare-19-2026-11-23-weekly-signals.csv",
           "8519cb4babee291703cb7851cdfa745c02b3bef6", 19, "2026-10-20", "2026-11-23"),
}


def sign(value):
    return (value > 0) - (value < 0)


def diagnose(weekly):
    """Five complete nonnegative integer weeks, or None for unavailable input.

    Exact rational strings are used for noninteger values. Zero is a distinct
    direction; an all-zero prior baseline does not make a relative lift valid.
    """
    if not isinstance(weekly, (list, tuple)) or len(weekly) != 5:
        return None
    if any(type(value) is not int or value < 0 for value in weekly):
        return None
    prior = sorted(weekly[:4])
    latest = weekly[4]
    low, high = latest - prior[2], latest - prior[1]
    delta = signals(weekly)[1]
    mean_delta = latest - Fraction(sum(prior), 4)
    return {
        "leave_one_out_min_delta": low,
        "leave_one_out_max_delta": high,
        "direction_sensitive": sign(low) != sign(high),
        "mean_delta_exact": str(mean_delta),
        "mean_direction_differs": sign(mean_delta) != sign(delta),
    }


def report(panel, root=ROOT):
    """Read only the exact accepted CSV; reject altered or incomplete inputs."""
    path, pin, count, start, end = PANELS[panel]
    raw = (root / path).read_bytes()
    git_blob = sha1(f"blob {len(raw)}\0".encode("ascii") + raw,
                    usedforsecurity=False).hexdigest()
    if git_blob != pin:
        raise ValueError("accepted CSV blob mismatch")
    reader = csv.DictReader(StringIO(raw.decode("utf-8"), newline=""))
    rows = []
    seen = set()
    for row in reader:
        key = row["project_page_id"]
        if key in seen or row["observation_start"] != start or row["observation_end"] != end:
            raise ValueError("unexpected identity or observation window")
        if (row["method_version"], row["access"], row["agent"], row["provenance_status"]) != (
            "v0-empirical-35d", "all-access", "user",
            "runtime_reported_transport_not_independently_authenticated"
        ):
            raise ValueError("unexpected source or method")
        seen.add(key)
        weeks = [int(row[f"week{i}"]) for i in range(1, 6)]
        baseline, delta, relative, step, opposite = signals(weeks)
        if (Fraction(row["prior4_median"]) != baseline
                or Fraction(row["median_delta"]) != delta
                or int(row["adjacent_week_step"]) != step
                or int(row["opposite_nonzero_signs"]) != int(opposite)):
            raise ValueError("canonical signal mismatch")
        rows.append({"project_page_id": key, "title": row["title"],
                     **diagnose(weeks)})
    if len(rows) != count:
        raise ValueError("unexpected cohort size")
    return {
        "diagnostic_version": VERSION,
        "source_csv": path,
        "source_csv_sha256": sha256(raw).hexdigest(),
        "observation_start": start,
        "observation_end": end,
        "coverage": count,
        "direction_sensitive_count": sum(r["direction_sensitive"] for r in rows),
        "mean_direction_differs_count": sum(r["mean_direction_differs"] for r in rows),
        "rows": rows,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", choices=tuple(PANELS))
    args = parser.parse_args(argv)
    try:
        result = report(args.panel)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"BASELINE_DIAGNOSTIC_REJECTED: {exc}\n")
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
