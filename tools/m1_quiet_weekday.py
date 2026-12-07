"""Replay the historical quiet experiment with the same weekday omitted per week."""
import argparse
import csv
import json
from fractions import Fraction
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ZIP_SHA = "882675fe574f0e675b5834cfaf7a4a24469427e0d00ec359ac43c9b8017f9f87"
ZIP_SIZE = 4697
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
METHOD = "exploratory-quiet-omit-weekday-v1"


def variants(daily, profiles):
    if len(daily) != 35 or any(type(n) is not int or not 0 <= n < 2**53 for n in daily):
        raise ValueError("35 complete safe integer daily counts required")
    result = {}
    for name, omit in (("full", None), *zip(DAYS, range(7))):
        k = 7 if omit is None else 6
        weeks = [sum(daily[i+j] for j in range(7) if j != omit) for i in range(0, 35, 7)]
        if any(n >= 2**53 for n in weeks):
            raise ValueError("unsafe weekly total")
        reference = Fraction(sum(weeks[:2]), 2)
        matches = [[floor, q, r] for floor, q, r in profiles
                   if min(weeks[:2]) >= Fraction(floor*k, 7)
                   and max(weeks[2:4]) <= reference * Fraction(q, 4)
                   and weeks[4] > max(weeks[2:4])
                   and weeks[4] >= reference * Fraction(r, 4)]
        result[name] = {"counts": weeks, "matched": matches}
    return result


def build(raw):
    if len(raw) != ZIP_SIZE or sha256(raw).hexdigest() != ZIP_SHA:
        raise ValueError("original historical ZIP mismatch")
    from . import m1_quiet_historical as historical
    from . import m1_quiet_sensitivity as quiet
    from . import rolling_pageview_source as transport

    expected = {"receipt.json", "report.json"} | {f"raw/{key}.json" for key, _, _ in historical.PANEL}
    with ZipFile(BytesIO(raw)) as archive, TemporaryDirectory() as tmp:
        names = archive.namelist()
        if len(names) != len(expected) or set(names) != expected or archive.testzip() is not None:
            raise ValueError("unexpected archive inventory or CRC")
        root = Path(tmp)
        (root / "raw").mkdir()
        for name in sorted(expected):
            (root / name).write_bytes(archive.read(name))
        original = historical.verify(root)
        receipt = json.loads((root / "receipt.json").read_bytes())
        rows = []
        for key, project, title in historical.PANEL:
            daily = transport.parse_pageviews((root / "raw" / f"{key}.json").read_bytes(),
                                              {"project": project, "title": title}, historical.START, historical.END)
            result = variants([row["views"] for row in daily], quiet.PROFILES)
            rows.append({"id": key, "variants": result})
        for row, prior in zip(rows, original["rows"]):
            if row["id"] != prior["id"] or row["variants"]["full"]["counts"] != prior["weeks"]:
                raise ValueError("full-week replay mismatch")
        for profile, prior in zip(quiet.PROFILES, original["profiles"]):
            if [row["id"] for row in rows if list(profile) in row["variants"]["full"]["matched"]] != prior["matches"]:
                raise ValueError("full-week profile mismatch")
        return {"method": METHOD, "profile_method": original["profile_method"],
                "observation_start": original["observation_start"], "observation_end": original["observation_end"],
                "provenance": receipt["provenance"], "source_zip_sha256": ZIP_SHA,
                "source_report_sha256": sha256((root / "report.json").read_bytes()).hexdigest(),
                "scope": "Same weekday omitted in every week; six observed days; floor scaled by 6/7; no imputation, new observations, causal or lifecycle claim.",
                "rows": rows}


def decision_margins(weeks, days, profile):
    """Signed exact request-count margins; strict increase alone excludes equality."""
    if len(weeks) != 5 or any(type(n) is not int or not 0 <= n < 2**53 for n in weeks):
        raise ValueError("five complete safe integer weekly totals required")
    if type(days) is not int or days not in (6, 7):
        raise ValueError("expected six or seven observed days")
    floor, q, r = profile
    if any(type(n) is not int for n in profile) or floor not in (20, 100) or q not in (1, 2, 3) or r not in (3, 4):
        raise ValueError("unknown experimental profile")
    reference = Fraction(sum(weeks[:2]), 2)
    quiet_peak = max(weeks[2:4])
    margins = (min(weeks[:2]) - Fraction(floor*days, 7),
               reference * Fraction(q, 4) - quiet_peak,
               Fraction(weeks[4] - quiet_peak),
               weeks[4] - reference * Fraction(r, 4))
    failed = [name for i, (name, value) in enumerate(zip(
        ("earlier_activity", "quiet_ceiling", "strict_increase", "recovery_floor"), margins))
        if value < 0 or (i == 2 and value == 0)]
    return margins, failed


def render_csv(report, profiles, *, explain=False):
    """Export decisions; opt-in margins reconcile rather than change the match flag."""
    metadata = ("method", "profile_method", "observation_start", "observation_end",
                "provenance", "source_zip_sha256", "source_report_sha256", "scope")
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow([*metadata, "title_query_id", "variant", "days_per_week",
                     "week1", "week2", "week3", "week4", "week5", "full_week_floor",
                     "effective_floor_numerator", "effective_floor_denominator",
                     "quiet_max_numerator", "recovery_min_numerator", "fraction_denominator",
                     "matched", *(["earlier_activity_margin_requests", "quiet_ceiling_margin_requests",
                                    "strict_increase_margin_requests", "recovery_floor_margin_requests",
                                    "failed_constraints"] if explain else [])])
    prefix = [report[key] for key in metadata]
    for row in report["rows"]:
        for name in ("full", *DAYS):
            value = row["variants"][name]
            days = 7 if name == "full" else 6
            for floor, q, r in profiles:
                matched = [floor, q, r] in value["matched"]
                extra = []
                if explain:
                    margins, failed = decision_margins(value["counts"], days, (floor, q, r))
                    if matched != (not failed):
                        raise ValueError("explanation disagrees with observed variant decision")
                    extra = [*(str(n) for n in margins), "|".join(failed)]
                writer.writerow([*prefix, row["id"], name, days, *value["counts"], floor,
                                 floor*days, 7, q, r, 4, int(matched), *extra])
    return output.getvalue()


def main():
    from . import m1_quiet_historical as historical

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--format", choices=("json", "csv", "explained-csv"), default="json",
                        help="explained-csv adds exact signed margins (fractions) and failed constraints")
    args = parser.parse_args()
    with args.archive.open("rb") as source:
        report = build(source.read(ZIP_SIZE+1))
    if args.format in ("csv", "explained-csv"):
        from . import m1_quiet_sensitivity as quiet
        print(render_csv(report, quiet.PROFILES, explain=args.format == "explained-csv"), end="")
    else:
        print(historical.encode(report).decode(), end="")


if __name__ == "__main__":
    main()
