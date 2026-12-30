"""Exploratory quiet/recovery thresholds on one pinned dated reader; not labels."""
import argparse
import csv
from fractions import Fraction
from html import escape
from io import StringIO
import json
from pathlib import Path
import re
import sys

VERSION = "quiet-recovery-sensitivity-v1"
PROFILES = tuple((floor, q, r) for floor in (20, 100)
                 for q in (1, 2, 3) for r in (3, 4))


def assess(weeks, profile):
    if len(weeks) != 5 or any(type(n) is not int or not 0 <= n < 2**53 for n in weeks):
        raise ValueError("five complete safe integer weekly totals required")
    if profile not in PROFILES:
        raise ValueError("unknown experimental profile")
    floor, q, r = profile
    reference = Fraction(weeks[0] + weeks[1], 2)
    eligible = min(weeks[:2]) >= floor
    quiet = eligible and max(weeks[2:4]) <= reference * Fraction(q, 4)
    recovered = quiet and weeks[4] > max(weeks[2:4]) and weeks[4] >= reference * Fraction(r, 4)
    return {"earlier_activity": eligible, "quiet": quiet, "matched": recovered}


def gate_counts(weeks):
    """Count nested gate passes across the fixed experimental profiles."""
    outcomes = [assess(weeks, profile) for profile in PROFILES]
    return tuple(sum(result[gate] for result in outcomes)
                 for gate in ("earlier_activity", "quiet", "matched"))


def summarize(rows):
    profiles = []
    for profile in PROFILES:
        results = [(row["id"], assess(row["weeks"], profile)) for row in rows]
        floor, q, r = profile
        profiles.append({"floor_each_earlier_week": floor, "quiet_max_fraction": str(Fraction(q, 4)),
                         "recovery_min_fraction": str(Fraction(r, 4)),
                         "eligible": sum(a["earlier_activity"] for _, a in results),
                         "quiet": sum(a["quiet"] for _, a in results),
                         "matches": [key for key, a in results if a["matched"]]})
    return profiles


def build(raw, panel="dec1-signal"):
    from . import m1_weekday_sensitivity as source
    checked = source.extract(raw, panel)  # exact hash, dates, identities, complete cohort
    rows = []
    text = raw.decode("utf-8")
    for row in checked["rows"]:
        pattern = rf'<tr id="day-{re.escape(row["id"])}-\d{{4}}-\d{{2}}-\d{{2}}"><th scope="row">[^<]+</th><td>([\d,]+)</td></tr>'
        counts = [int(n.replace(",", "")) for n in re.findall(pattern, text)]
        if len(counts) != 35:
            raise ValueError("incomplete source history")
        weeks = [sum(counts[i:i+7]) for i in range(0, 35, 7)]
        rows.append({"id": row["id"], "title": row["title"], "weeks": weeks})
    return {"method": VERSION, "source": checked["source"], "source_html_sha256": checked["source_html_sha256"],
            "observation_start": checked["observation_start"], "observation_end": checked["observation_end"],
            "title_histories": len(rows), "daily_observations": len(rows)*35,
            "scope": "exploratory threshold sensitivity; not a lifecycle classification", "rows": rows,
            "profiles": summarize(rows)}


def render_quiet_failures(rows):
    """Explain failed recovery conditions only after the nested quiet gate passes."""
    from .m1_quiet_weekday import decision_margins

    entries = []
    ids = set()
    for row in rows:
        for profile in PROFILES:
            result = assess(row["weeks"], profile)
            if not result["quiet"] or result["matched"]:
                continue
            margins, failed = decision_margins(row["weeks"], 7, profile)
            if not failed or any(name not in ("strict_increase", "recovery_floor") for name in failed):
                raise ValueError("quiet-gate explanation mismatch")
            floor, q, r = profile
            key = row["id"]
            ids.add(key)
            failures = "; ".join(
                f'{label}: {margins[index]} requests'
                for index, name, label in ((2, "strict_increase", "Strict increase"),
                                           (3, "recovery_floor", "Recovery floor"))
                if name in failed)
            entries.append(
                f'<li><a href="#quiet-{escape(key, quote=True)}">'
                f'{escape(row["title"])} · {key.split("-")[1].upper()}</a> — '
                f'floor {floor}, quiet {q}/4, recovery {r}/4: {failures}</li>')
    body = ('<ul>' + ''.join(entries) + '</ul>' if entries else
            '<p>No profile passed the quiet gate and then failed recovery.</p>')
    html = ('<section aria-labelledby="quiet-failures"><h2 id="quiet-failures">'
            'Quiet weeks without recovery</h2>'
            f'<p>{len(ids)} title histories · {len(entries)} title/profile scenarios. '
            'These passed earlier activity and quietness but failed at least one recovery condition. '
            'Negative margins fail; strict increase also fails at zero. '
            'Overlapping profiles are not probabilities or lifecycle labels.</p>'
            + body + '</section>')
    return html, ids


def render(report):
    source = escape(report["source"], quote=True)
    matched_profiles = sum(bool(p["matches"]) for p in report["profiles"])
    matched_titles = {key for p in report["profiles"] for key in p["matches"]}
    from .m1_weekday_sensitivity import (DEC06_SOURCE, DEC08_SOURCE, DEC14_ROUTE,
                                         DEC25_SOURCE, DEC25_MEMBER)
    artifact_members = {DEC06_SOURCE: "edition/index.html",
                        DEC08_SOURCE: "historical/index.html", DEC25_SOURCE: DEC25_MEMBER}
    member = artifact_members.get(report["source"])
    artifact_only = member is not None
    rows_by_id = {row["id"]: row for row in report["rows"]}
    if not matched_titles <= rows_by_id.keys():
        raise ValueError("unknown matching title identity")
    if len(rows_by_id) != len(report["rows"]) or report["profiles"] != summarize(report["rows"]):
        raise ValueError("experimental profile replay mismatch")

    quiet_failures, quiet_ids = (render_quiet_failures(report["rows"])
                                 if report["source"] in (DEC08_SOURCE, DEC14_ROUTE, DEC25_SOURCE) else ("", set()))

    def title_label(row):
        return ('<span lang="'+row["id"].split('-')[1]+'">'+escape(row["title"])
                +'</span> · '+row["id"].split('-')[1].upper())

    def title_cell(row):
        label = title_label(row)
        if artifact_only:
            return label
        return '<a href="'+source+'#'+escape(row["id"], quote=True)+'">'+label+'</a>'

    def row_start(row):
        if row["id"] in matched_titles or row["id"] in quiet_ids:
            return '<tr id="quiet-'+escape(row["id"], quote=True)+'" tabindex="-1">'
        return '<tr>'

    def match_cell(profile):
        matches = profile["matches"]
        if not matches:
            return "0"
        links = [('<a href="#quiet-'+escape(key, quote=True)+'">'+title_label(rows_by_id[key])+'</a>')
                 for key in matches]
        return str(len(matches))+': '+', '.join(links)

    def gate_summary(row):
        activity, quiet, matched = gate_counts(row["weeks"])
        total = len(PROFILES)
        return (f'<small class="gate-summary">Activity {activity}/{total} · '
                f'Quiet {quiet}/{total} · Match {matched}/{total}</small>')

    rows = ''.join(row_start(row)+'<th scope="row">'+title_cell(row)+gate_summary(row)+'</th>'
                   +''.join(f'<td>{n:,}</td>' for n in row["weeks"])+'</tr>' for row in report["rows"])
    artifact_note = ('<p><a href="'+source+'">Retained source archive</a> (GitHub sign-in may be required). '
                     f'Extract {member} to inspect the exact daily tables. This edition is not asserted to be published.</p>'
                     if artifact_only else '')
    profiles = ''.join(f'<tr><td>{p["floor_each_earlier_week"]}</td><td>{p["quiet_max_fraction"]}</td>'
                       f'<td>{p["recovery_min_fraction"]}</td><td>{p["eligible"]}</td><td>{p["quiet"]}</td>'
                       f'<td>{match_cell(p)}</td></tr>' for p in report["profiles"])
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Dayflare · Quiet and recovery sensitivity</title><style>body{margin:0;background:#f4f7fa;color:#17283b;font:1rem/1.5 system-ui}'
            'main{max-width:60rem;margin:auto;padding:1rem}section{background:white;border:1px solid #bbcbd9;border-radius:.75rem;padding:1rem;margin:1rem 0}'
            '.outcome{padding:.75rem;border-left:4px solid #164c85;background:#e6eff9;border-radius:.25rem}'
            '.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:.4rem;border-bottom:1px solid #bbcbd9}'
            '.gate-summary{display:block;max-width:13rem;font-size:.8rem;font-weight:400;color:#334c62;line-height:1.4;margin-top:.25rem}'
            'a{color:#164c85}:focus-visible{outline:3px solid #164c85;outline-offset:2px}code{overflow-wrap:anywhere}</style><main>'
            '<h1>What would count as a return after quiet weeks?</h1>'
            f'<p>{report["observation_start"]} – {report["observation_end"]} UTC · {report["title_histories"]} selected EN/RU title histories · {report["daily_observations"]} daily request counts. Historical, not live.</p>'
            f'<p class="outcome" id="quiet-outcome"><strong>{matched_profiles} of {len(report["profiles"])} experimental profiles found a match.</strong> '
            f'{len(matched_titles)} of {report["title_histories"]} selected title histories matched at least one profile.</p>'
            '<p>Hypothetical profiles only. Both first weeks must reach the activity floor; their mean is the reference. Both next weeks must be at or below the quiet fraction of that reference. The last week must exceed both quiet weeks and reach the recovery fraction. A first-time spike with no earlier activity is not a match.</p>'
            '<p>These are title-scoped pageview requests, not people. No thresholds are frozen; no matches does not prove that returns never occur. This selected 35-day sample does not establish seasonality or historical identity continuity.</p>'
            '<p>The weekly table shows how many of the 12 experimental profiles each title passes at each successive gate: activity, quiet, then match. These are counts of profiles, not requests or lifecycle labels.</p>'
            '<p id="table-guide">On narrow screens, scroll each table sideways. Keyboard users can focus either table region and use the arrow keys.</p>'
            + artifact_note + quiet_failures + '<section><h2>Threshold sensitivity</h2><div class="scroll" tabindex="0" role="region" aria-label="Threshold table" aria-describedby="table-guide"><table><caption>Twelve experimental profiles</caption><thead><tr>'
            '<th scope="col">Floor</th><th scope="col">Quiet max</th><th scope="col">Recovery min</th><th scope="col">Eligible</th><th scope="col">Quiet</th><th scope="col">Matches</th></tr></thead><tbody>'+profiles+'</tbody></table></div></section>'
            '<section><h2>Exact weekly counts</h2><div class="scroll" tabindex="0" role="region" aria-label="Weekly counts" aria-describedby="table-guide"><table><caption>Earlier weeks 1–2, quiet candidate weeks 3–4, latest week 5</caption>'
            '<thead><tr><th scope="col">Title</th>'+''.join(f'<th scope="col">W{i}</th>' for i in range(1,6))+'</tr></thead><tbody>'+rows+'</tbody></table></div></section>'
            f'<p>Source HTML SHA-256: <code>{report["source_html_sha256"]}</code></p><p><a href="https://github.com/drevendev/Dayflare">Source and feedback on GitHub</a></p></main></html>')


def render_explained_csv(report):
    """Export exact seven-day decision margins without changing the existing report."""
    from .m1_quiet_weekday import decision_margins

    rows = report["rows"]
    ids = [row["id"] for row in rows]
    if len(set(ids)) != len(ids) or any(not re.fullmatch(r"detail-(en|ru)-wikipedia-[1-9][0-9]*", key) for key in ids):
        raise ValueError("invalid or duplicate local title identity")
    if report["profiles"] != summarize(rows):
        raise ValueError("experimental profile replay mismatch")
    metadata = ("method", "source", "source_html_sha256", "observation_start", "observation_end", "scope")
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow([*metadata, "local_title_id", "week1", "week2", "week3", "week4", "week5",
                     "floor_each_earlier_week", "quiet_max_fraction", "recovery_min_fraction", "matched",
                     "earlier_activity_margin_requests", "quiet_ceiling_margin_requests",
                     "strict_increase_margin_requests", "recovery_floor_margin_requests", "failed_constraints"])
    prefix = [report[key] for key in metadata]
    for row in rows:
        for profile in PROFILES:
            floor, q, r = profile
            margins, failed = decision_margins(row["weeks"], 7, profile)
            matched = assess(row["weeks"], profile)["matched"]
            if matched != (not failed):
                raise ValueError("explanation disagrees with profile decision")
            writer.writerow([*prefix, row["id"], *row["weeks"], floor, str(Fraction(q, 4)),
                             str(Fraction(r, 4)), int(matched), *(str(n) for n in margins), "|".join(failed)])
    return output.getvalue()


def render_weekday_explained_csv(raw, panel):
    """Evaluate the same profiles after each matched UTC weekday omission."""
    from . import m1_weekday_sensitivity as source
    from .m1_quiet_weekday import decision_margins

    if panel != "dec08":
        raise ValueError("matched quiet weekday export requires the dec08 panel")
    report = build(raw, panel)
    text = raw.decode("utf-8")
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["method", "profile_method", "source", "source_html_sha256",
                     "observation_start", "observation_end", "local_title_id",
                     "omitted_utc_weekday", "days_per_week", "week1", "week2", "week3", "week4", "week5",
                     "full_week_floor", "effective_floor_requests", "quiet_max_fraction", "recovery_min_fraction",
                     "matched", "full_week_matched", "match_changed",
                     "earlier_activity_margin_requests", "quiet_ceiling_margin_requests",
                     "strict_increase_margin_requests", "recovery_floor_margin_requests", "failed_constraints"])
    prefix = ["quiet-recovery-matched-weekday-v1", VERSION, report["source"], report["source_html_sha256"],
              report["observation_start"], report["observation_end"]]
    for row in report["rows"]:
        pattern = rf'<tr id="day-{re.escape(row["id"])}-\d{{4}}-\d{{2}}-\d{{2}}"><th scope="row">[^<]+</th><td>([\d,]+)</td></tr>'
        daily = [int(n.replace(",", "")) for n in re.findall(pattern, text)]
        if len(daily) != 35:
            raise ValueError("incomplete source history")
        for omit in (None, *range(7)):
            days = 7 if omit is None else 6
            label = "none" if omit is None else source.WEEKDAYS[(source.DEC08_START.weekday() + omit) % 7]
            weeks = [sum(daily[i+j] for j in range(7) if j != omit) for i in range(0, 35, 7)]
            for profile in PROFILES:
                floor, q, r = profile
                margins, failed = decision_margins(weeks, days, profile)
                full = assess(row["weeks"], profile)["matched"]
                matched = not failed
                if omit is None and (weeks != row["weeks"] or matched != full):
                    raise ValueError("full-week quiet replay mismatch")
                writer.writerow([*prefix, row["id"], label, days, *weeks, floor, str(Fraction(floor*days, 7)),
                                 str(Fraction(q, 4)), str(Fraction(r, 4)), int(matched), int(full), int(matched != full),
                                 *(str(n) for n in margins), "|".join(failed)])
    return output.getvalue()


def render_weekday_switch_html(csv_text, titles):
    """Present only changed decisions from the validated weekday CSV."""
    from .m1_weekday_sensitivity import DEC08_IDS, WEEKDAYS

    reader = csv.DictReader(StringIO(csv_text))
    metadata = ("method", "profile_method", "source", "source_html_sha256",
                "observation_start", "observation_end")
    identity = ("local_title_id", "full_week_floor", "quiet_max_fraction",
                "recovery_min_fraction")
    fields = (*metadata, *identity, "omitted_utc_weekday", "days_per_week",
              "matched", "full_week_matched", "match_changed",
              "effective_floor_requests", *(f"week{i}" for i in range(1, 6)),
              "earlier_activity_margin_requests", "quiet_ceiling_margin_requests",
              "strict_increase_margin_requests", "recovery_floor_margin_requests")
    if (not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames)
            or not set(fields) <= set(reader.fieldnames)):
        raise ValueError("invalid weekday decision report columns")
    rows = list(reader)
    if not rows or set(titles) != set(DEC08_IDS):
        raise ValueError("incomplete weekday decision report")
    def key(row):
        return tuple(row[k] for k in identity)
    expected = {(title, str(floor), str(Fraction(q, 4)), str(Fraction(r, 4)), day)
                for title in titles for floor, q, r in PROFILES
                for day in ("none", *WEEKDAYS)}
    actual = set()
    first_metadata = tuple(rows[0][field] for field in metadata)
    for row in rows:
        if None in row or any(row[field] is None or row[field] == "" for field in fields):
            raise ValueError("invalid weekday decision report row")
        if tuple(row[field] for field in metadata) != first_metadata:
            raise ValueError("inconsistent weekday decision report metadata")
        day = row["omitted_utc_weekday"]
        scenario = (*key(row), day)
        if scenario not in expected or scenario in actual:
            raise ValueError("unexpected or duplicate weekday decision scenario")
        actual.add(scenario)
        if (row["days_per_week"] != ("7" if day == "none" else "6")
                or any(row[field] not in ("0", "1")
                       for field in ("matched", "full_week_matched", "match_changed"))):
            raise ValueError("invalid weekday decision flags or duration")
    if actual != expected:
        raise ValueError("incomplete weekday decision report")
    baseline = {key(row): row for row in rows if row["omitted_utc_weekday"] == "none"}
    for row in rows:
        full = baseline[key(row)]["matched"]
        if (row["full_week_matched"] != full
                or row["match_changed"] != str(int(row["matched"] != full))):
            raise ValueError("inconsistent weekday decision flags")
    changed = [row for row in rows if row["match_changed"] == "1"]
    def e(value):
        return escape(str(value), quote=True)
    def decision(row):
        return "Matches hypothetical profile" if row["matched"] == "1" else "Does not match"
    def counts(row):
        return " / ".join(e(row[f"week{i}"]) for i in range(1, 6))
    cards = []
    for row in changed:
        original = baseline[key(row)]
        title_id = row["local_title_id"]
        lang = title_id.split("-")[1]
        margins = "".join(f'<tr><th scope="row">{label}</th><td>{e(original[field])}</td><td>{e(row[field])}</td></tr>'
                          for label, field in (("Earlier activity", "earlier_activity_margin_requests"),
                                               ("Quiet ceiling", "quiet_ceiling_margin_requests"),
                                               ("Strict increase", "strict_increase_margin_requests"),
                                               ("Recovery floor", "recovery_floor_margin_requests")))
        cards.append(f'<section><h2><span lang="{e(lang)}">{e(titles[title_id])}</span> · {e(lang.upper())} · omit {e(row["omitted_utc_weekday"])}</h2>'
                     f'<p>Full-week floor {e(row["full_week_floor"])}; six-day floor {e(row["effective_floor_requests"])}; '
                     f'quiet {e(row["quiet_max_fraction"])}; recovery {e(row["recovery_min_fraction"])}.</p>'
                     f'<p><strong>Full weeks:</strong> {decision(original)}<br>W1–W5: {counts(original)}</p>'
                     f'<p><strong>Matched six-day weeks:</strong> {decision(row)}<br>W1–W5: {counts(row)}</p>'
                     '<table><caption>Exact signed margins (requests)</caption><thead><tr><th scope="col">Constraint</th>'
                     '<th scope="col">7 days</th><th scope="col">6 days</th></tr></thead><tbody>'+margins+'</tbody></table>'
                     f'<p>Local identity: <code>{e(title_id)}</code></p></section>')
    first = rows[0]
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Dayflare · Quiet decision switches</title><style>body{margin:0;background:#f4f7fa;color:#17283b;font:1rem/1.5 system-ui}'
            'main{max-width:60rem;margin:auto;padding:1rem}section{background:white;border:1px solid #bbcbd9;border-radius:.75rem;padding:1rem;margin:1rem 0}'
            'table{width:100%;border-collapse:collapse;table-layout:fixed;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:.3rem;border-bottom:1px solid #bbcbd9;overflow-wrap:anywhere}'
            'th:first-child{width:44%}code{overflow-wrap:anywhere}a{color:#164c85}:focus-visible{outline:3px solid #164c85;outline-offset:2px}</style><main>'
            '<h1>Does omitting a weekday change the quiet/recovery decision?</h1>'
            f'<p>{e(first["observation_start"])} – {e(first["observation_end"])} UTC · historical, not live.</p>'
            f'<p><strong>{len(changed)} changed scenarios across {len({r["local_title_id"] for r in changed})} of {len(titles)} title histories.</strong> '
            f'{len(rows):,} scenarios evaluated; only changes shown below.</p>'
            '<p>Each six-day scenario omits the same UTC weekday from all five weeks and scales the activity floor by 6/7. '
            'Negative margins fail; strict increase also fails at zero. Compare like-duration weeks, not raw seven-day versus six-day counts. '
            'These hypothetical switches are not observed returns, probabilities, lifecycle labels or unique readers.</p>'
            + (''.join(cards) if cards else '<p>No decision changed in any matched weekday omission.</p>')
            + f'<p><a href="{e(first["source"])}">Retained source archive</a> (sign-in may be required). '
            'Extract historical/index.html. This local diagnostic is not a Pages publication. '
            'Use --weekday-explained-csv for all scenarios.</p>'
            f'<p>Source HTML SHA-256: <code>{e(first["source_html_sha256"])}</code></p></main></html>')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reader", type=Path)
    output_format = parser.add_mutually_exclusive_group()
    output_format.add_argument("--html", action="store_true")
    output_format.add_argument("--explained-csv", action="store_true",
                               help="export exact per-title decision margins for all experimental profiles")
    output_format.add_argument("--weekday-explained-csv", action="store_true",
                               help="export Dec 8 full-week and matched six-day quiet/recovery decisions")
    output_format.add_argument("--weekday-html", action="store_true",
                               help="show Dec 8 changed quiet/recovery decisions in standalone HTML")
    parser.add_argument("--panel", choices=("dec1-signal", "dec03", "dec06-low-volume", "nov23-niche", "dec08", "dec14", "dec25"), default="dec1-signal")
    parser.add_argument("--output", type=Path,
                        help="Write complete UTF-8 bytes to a new file without replacement")
    args = parser.parse_args(argv)
    try:
        raw = args.reader.read_bytes()
        if args.weekday_explained_csv or args.weekday_html:
            output = render_weekday_explained_csv(raw, args.panel)
            if args.weekday_html:
                titles = {row["id"]: row["title"] for row in build(raw, args.panel)["rows"]}
                output = render_weekday_switch_html(output, titles) + "\n"
        else:
            report = build(raw, args.panel)
            if args.explained_csv:
                output = render_explained_csv(report)
            else:
                output = (render(report) if args.html else json.dumps(report, ensure_ascii=False, indent=2)) + "\n"
        if args.output is not None:
            from .m1_30_signal_csv import _write_new_csv
            _write_new_csv(args.output, output.encode("utf-8"))
        elif hasattr(sys.stdout, "buffer"):
            sys.stdout.buffer.write(output.encode("utf-8"))
        else:
            sys.stdout.write(output)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"QUIET_DIAGNOSTIC_REJECTED: {exc}\n")


if __name__ == "__main__":
    main()
