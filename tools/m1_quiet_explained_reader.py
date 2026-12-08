"""Offline, unpublished reader for exact experimental quiet-recovery margins."""
import argparse
import csv
from html import escape
from io import StringIO
from pathlib import Path

from . import m1_quiet_weekday as weekday

MARGINS = ("earlier_activity", "quiet_ceiling", "strict_increase", "recovery_floor")
LABELS = ("Earlier activity", "Quiet ceiling", "Strict increase", "Recovery floor")


def render(report, profiles, titles, *, verified=False, languages=None, matches_only=False):
    """Use the canonical CSV decisions, not a second implementation of the method."""
    profiles = tuple(profiles)
    rows = list(csv.DictReader(StringIO(weekday.render_csv(report, profiles, explain=True))))
    by_key = {(r["title_query_id"], r["variant"], int(r["full_week_floor"]),
               int(r["quiet_max_numerator"]), int(r["recovery_min_numerator"])): r for r in rows}
    ids = [r["id"] for r in report["rows"]]
    if (len(ids) != len(set(ids)) or set(ids) != set(titles) or
            len(rows) != len(by_key) or len(rows) != len(ids)*8*len(profiles)):
        raise ValueError("unexpected scenario inventory")
    if not ids or not profiles:
        raise ValueError("empty diagnostic")
    languages = {key: "en" for key in ids} if languages is None else languages
    if set(languages) != set(ids) or any(lang not in ("en", "ru") for lang in languages.values()):
        raise ValueError("unexpected title language inventory")
    # Put the previously observed boundary case first, without changing its values.
    ids.sort(key=lambda key: (key != "ru-f1", key))
    profiles = sorted(profiles, key=lambda p: (p != (20, 3, 3), p))
    cards = []
    visible_groups = 0
    for i, key in enumerate(ids):
        name = escape(titles[key])
        lang = languages[key]
        label_name = f'<span lang="{lang}">{name}</span> · {lang.upper()}'
        groups = []
        for j, (floor, q, r) in enumerate(profiles):
            lines = []
            matches = 0
            for variant in ("full", *weekday.DAYS):
                row = by_key[key, variant, floor, q, r]
                matched = row["matched"] == "1"
                matches += matched
                failed = set(row["failed_constraints"].split("|"))
                values = " · ".join(escape(row[f"week{k}"]) for k in range(1, 6))
                cells = "".join(f'<td class="{"fail" if m in failed else ""}">'
                                f'{escape(row[m+"_margin_requests"])}'
                                f'{" (fails)" if m in failed else ""}</td>' for m in MARGINS)
                label = "Full week" if variant == "full" else f"Omit {variant}"
                lines.append(f'<tr><th scope="row">{label}</th><td>{values}</td>'
                             f'{cells}<td>{"Match" if matched else "No match"}</td></tr>')
            def outcome(variant):
                row = by_key[key, variant, floor, q, r]
                if row["matched"] == "1":
                    return "Match"
                failed = set(row["failed_constraints"].split("|"))
                return "No match: " + ", ".join(
                    f'{label} ({escape(row[m+"_margin_requests"])})'
                    for m, label in zip(MARGINS, LABELS) if m in failed)
            if matches_only and not matches:
                continue
            visible_groups += 1
            profile_label = f" — floor {floor}, quiet {q}/4, recovery {r}/4"
            caption = f"{name} · {lang.upper()}{profile_label}"
            groups.append(f'<details{" open" if not groups else ""}><summary>Floor {floor} · quiet {q}/4 · recovery {r}/4 — {matches}/8 scenarios match</summary>'
                          f'<p>Full week: {outcome("full")}<br>Omit Sun: {outcome("Sun")}</p>'
                          f'<div class="scroll" tabindex="0" role="region" aria-label="{caption}"><table>'
                          f'<caption>{label_name}{profile_label}</caption><thead><tr><th scope="col">Variant</th><th scope="col">W1–W5 requests</th>'
                          + "".join(f'<th scope="col">{label}</th>' for label in LABELS)
                          + '<th scope="col">Decision</th></tr></thead><tbody>' + "".join(lines)
                          + '</tbody></table></div></details>')
        if matches_only and not groups:
            continue
        cards.append(f'<details class="title"{" open" if not cards else ""}><summary>{label_name}</summary>'
                     + "".join(groups) + '</details>')
    status = ("UNPUBLISHED candidate · runtime-reported historical source · bounded replay evidence"
              if verified else "SYNTHETIC TEST FIXTURE — not upstream evidence")
    evidence = ('<p><a href="https://github.com/drevendev/Dayflare/actions/runs/47570409549/artifacts/15953741559">'
                'Original Actions ZIP (sign-in may be required)</a>. Provider expiry 4 January 2027, 21:18 UTC; '
                'durable retention not established by this reader. Rendering alone does not replay the original ZIP or authenticate upstream transport.</p>' if verified else '')
    focus = ""
    if matches_only:
        focus = (
            f'<section aria-labelledby="focus-heading"><h2 id="focus-heading">Matching-profile focus</h2>'
            f'<p>{visible_groups} of {len(ids)*len(profiles)} title/profile groups shown; '
            f'{len(cards)} of {len(ids)} title queries shown. Each visible group keeps all eight scenarios, '
            'including failures. Groups with no matches are omitted only from this view. '
            'Generate the default reader without --matches-only to inspect every group.</p>'
            + ('<p>No experimental profile matches any variant in this selection.</p>' if not cards else '')
            + '</section>')
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>Dayflare · Why did a quiet-recovery scenario match?</title><style>'
            '*{box-sizing:border-box}body{margin:0;background:#f4f7fa;color:#17283b;font:1rem/1.5 system-ui}'
            'main{max-width:70rem;margin:auto;padding:1rem}h1{line-height:1.15}p,summary,code{overflow-wrap:anywhere}'
            'details{margin:.75rem 0;border:1px solid #bbcbd9;border-radius:.5rem;padding:.75rem;background:white}'
            'summary{font-weight:600;cursor:pointer;min-height:44px;padding:.5rem}.title>summary{font-size:1.2rem}'
            '.scroll{overflow-x:auto;max-width:100%;margin-top:.5rem}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}'
            'caption{text-align:left;font-weight:600;padding:.5rem}td,th{text-align:left;padding:.5rem;border-bottom:1px solid #bbcbd9}'
            '.fail{color:#8a2430;font-weight:600}a{color:#164c85}:focus-visible{outline:3px solid #164c85;outline-offset:2px}'
            '</style></head><body><main><h1>Why did a quiet-recovery scenario match?</h1>'
            f'<p><strong>{status}</strong></p><p>{escape(report["observation_start"])} – {escape(report["observation_end"])} UTC · '
            f'{len(ids)} title queries · {len(rows)} experimental scenarios.</p>'
            '<p>Open a title and a profile. Compare the full week with the same weekday omitted from every week. '
            'Reference = arithmetic mean of W1 and W2. Quietness is tested against the larger of W3 and W4. '
            'Six-day variants scale the activity floor by 6/7 without imputing a missing day.</p>'
            '<section aria-labelledby="margin-guide"><h2 id="margin-guide">How the four margins are calculated</h2>'
            '<dl><dt>Earlier activity</dt><dd>min(W1, W2) − effective activity floor.</dd>'
            '<dt>Quiet ceiling</dt><dd>Reference × quiet fraction (q/4) − max(W3, W4).</dd>'
            '<dt>Strict increase</dt><dd>W5 − max(W3, W4).</dd>'
            '<dt>Recovery floor</dt><dd>W5 − reference × recovery fraction (r/4).</dd></dl>'
            '<p>For example, −169/4 requests means the final week is 42.25 requests below the recovery threshold.</p></section>'
            '<p>Each margin is a signed distance in requests from its condition. Negative fails; zero passes except strict increase. '
            'Fractions are exact (−169/4 means a shortfall of 42.25 requests). Scroll focused tables sideways with arrow keys. '
            'The scenarios overlap: match counts are not probabilities, validated lifecycle labels or evidence of causation.</p>'
            + focus + "".join(cards) + '<section><h2>Evidence and limits</h2>'
            '<p>Selected historical title queries, not representative, not people, and not proof of page-ID continuity or edition equivalence. '
            'Thresholds remain unfrozen. Method: <code>' + escape(report["method"]) + '</code>; profile method: <code>'
            + escape(report["profile_method"]) + '</code>.</p><p>Source ZIP SHA-256: <code>'
            + escape(report["source_zip_sha256"]) + '</code><br>Source report SHA-256: <code>'
            + escape(report["source_report_sha256"]) + '</code></p>'
            + evidence + '<p><a href="https://github.com/drevendev/Dayflare/issues/14">Methods and evidence</a> · '
            '<a href="https://github.com/drevendev/Dayflare">Source and feedback on GitHub</a></p></section></main></body></html>')


def build(raw, *, matches_only=False):
    report = weekday.build(raw)
    from . import m1_quiet_historical as historical
    from . import m1_quiet_sensitivity as quiet
    titles = {key: title for key, _, title in historical.PANEL}
    languages = {key: project.split('.')[0] for key, project, _ in historical.PANEL}
    return render(report, quiet.PROFILES, titles, verified=True, languages=languages, matches_only=matches_only)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--matches-only", action="store_true",
                        help="show matching title/profile groups with all eight variants; default shows every group")
    args = parser.parse_args()
    with args.archive.open("rb") as source:
        html = build(source.read(weekday.ZIP_SIZE+1), matches_only=args.matches_only)
    with args.output.open("x", encoding="utf-8", newline="\n") as target:
        target.write(html)


if __name__ == "__main__":
    main()
