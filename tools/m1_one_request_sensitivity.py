"""Export one-request sensitivity on an explicitly pinned historical reader.

Usage: python -m tools.m1_one_request_sensitivity reader.html > sensitivity.csv
Use --panel dec06-low-volume for the accepted Dec 6 visitor artifact's
edition/index.html. Its source is an Actions artifact (sign-in may be required),
not a claim that the edition is published. Use --panel dec14 for the immutable
December 14 public 20-title reader (10 November–14 December UTC).
Use --panel dec25 for the staged December 25 reader (21 November–25
December UTC); the source is an Actions artifact, not a published route.
Use --panel dec29 for the staged December 29 reader (25 November–29
December UTC); the source is an Actions artifact, not a published route.
The default remains Dec 1.
Only the original row is observed. Each other row changes one complete UTC
weekly total by one request, without assigning it to a particular day. A
negative weekly count is impossible and its scenario is omitted. This is a
hypothetical arithmetic stress test, not a confidence interval, error model,
threshold recommendation, lifecycle label, or additional measurement.
"""
import argparse
import csv
from fractions import Fraction
from io import StringIO
from pathlib import Path
import sys

VERSION = "one-request-sensitivity-v1"


def measure(weeks):
    if len(weeks) != 5 or any(type(n) is not int or n < 0 for n in weeks):
        raise ValueError("five complete nonnegative integer weekly totals required")
    prior = sorted(weeks[:4])
    baseline = Fraction(prior[1] + prior[2], 2)
    delta = weeks[4] - baseline
    relative = delta / baseline if baseline else None
    return baseline, delta, relative, weeks[4] - weeks[3]


def scenarios(weeks):
    measure(weeks)
    yield 0, 0, tuple(weeks)
    for i, count in enumerate(weeks):
        for change in (-1, 1):
            if count + change < 0:
                continue
            modified = list(weeks)
            modified[i] += change
            yield i + 1, change, tuple(modified)


def render_csv(report):
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(("method", "source", "source_html_sha256", "observation_start",
                     "observation_end", "title_history_id", "edition", "title",
                     "scenario", "changed_utc_week", "request_adjustment",
                     "week1", "week2", "week3", "week4", "week5",
                     "baseline_numerator", "baseline_denominator",
                     "median_delta_numerator", "median_delta_denominator",
                     "relative_lift_numerator", "relative_lift_denominator",
                     "relative_status", "prior_week_delta_requests"))
    prefix = (VERSION, *(report[k] for k in ("source", "source_html_sha256",
                                             "observation_start", "observation_end")))
    for row in sorted(report["rows"], key=lambda r: r["id"]):
        for week, adjustment, totals in scenarios(row["weeks"]):
            baseline, delta, relative, step = measure(totals)
            writer.writerow((*prefix, row["id"], row["id"].split("-")[1], row["title"],
                             "hypothetical" if week else "observed", week or "", adjustment,
                             *totals, baseline.numerator, baseline.denominator,
                             delta.numerator, delta.denominator,
                             "" if relative is None else relative.numerator,
                             "" if relative is None else relative.denominator,
                             "zero_baseline" if relative is None else "available", step))
    return output.getvalue()


def build(raw, panel="dec1-signal", *, html=False):
    if panel not in ("dec1-signal", "dec06-low-volume", "dec14", "dec25", "dec29"):
        raise ValueError("unknown one-request panel")
    from . import m1_quiet_sensitivity as source
    # Reuse the exact accepted HTML SHA, dates, title IDs and complete-history gate.
    report = source.build(raw, panel)
    if html:
        from .m1_one_request_view import render_html
        return render_html(report, measure, scenarios)
    return render_csv(report)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reader", type=Path)
    parser.add_argument("--panel", choices=("dec1-signal", "dec06-low-volume", "dec14", "dec25", "dec29"),
                        default="dec1-signal")
    parser.add_argument("--html", action="store_true", help="Render a static reader instead of CSV")
    parser.add_argument("--output", type=Path,
                        help="Write complete bytes to a new file without replacement")
    args = parser.parse_args(argv)
    try:
        result = build(args.reader.read_bytes(), args.panel, html=args.html).encode("utf-8")
        if args.output is not None:
            from .m1_30_signal_csv import _write_new_csv
            _write_new_csv(args.output, result)
        else:
            sys.stdout.buffer.write(result)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"ONE_REQUEST_DIAGNOSTIC_REJECTED: {exc}\n")


if __name__ == "__main__":
    main()
