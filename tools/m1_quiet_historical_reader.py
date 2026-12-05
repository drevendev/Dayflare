"""Render the exact accepted historical quiet experiment, offline and unpublished."""
import argparse
from datetime import timedelta
from hashlib import sha256
from html import escape
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from fractions import Fraction
import json

from . import m1_quiet_historical as historical

ZIP_SHA = "882675fe574f0e675b5834cfaf7a4a24469427e0d00ec359ac43c9b8017f9f87"
REPORT_SHA = "5b8a2360e132b80e76e965a93f5631ed1c9275c52cc471cf7873e078af3c6a58"
ARTIFACT = "https://github.com/drevendev/Dayflare/actions/runs/47570409549/artifacts/15953741559"


def build(raw):
    if len(raw) != 4697 or sha256(raw).hexdigest() != ZIP_SHA:
        raise ValueError("original historical ZIP mismatch")
    expected = {"report.json", "receipt.json"} | {
        "raw/" + key + ".json" for key, _, _ in historical.PANEL}
    with ZipFile(BytesIO(raw)) as archive, TemporaryDirectory() as tmp:
        entries = archive.infolist()
        names = [entry.filename for entry in entries]
        if (len(names) != len(set(names)) or set(names) - {"raw/"} != expected
                or any(entry.file_size > 1_048_576 for entry in entries)):
            raise ValueError("unexpected historical ZIP inventory")
        root = Path(tmp)
        (root / "raw").mkdir()
        for name in sorted(expected):
            (root / name).write_bytes(archive.read(name))
        report = historical.verify(root)
        receipt = json.loads((root / "receipt.json").read_bytes())
        if (receipt["provenance"] != "runtime_reported_not_independently_authenticated"
                or sha256((root / "report.json").read_bytes()).hexdigest() != REPORT_SHA):
            raise ValueError("accepted real report mismatch")
        return render(report, receipt=receipt)


def render(report, *, receipt=None):
    """Without a verified receipt this is a visibly synthetic test rendering."""
    rows = report["rows"]
    profiles = report["profiles"]
    matched = set(report["matched_title_queries"])
    matching = sum(bool(p["matches"]) for p in profiles)
    labels = {row["id"]: escape(row["title"]) for row in rows}
    cards = []
    for row in sorted(rows, key=lambda row: (row["id"] not in matched, row["id"])):
        key = escape(row["id"], quote=True)
        lang = row["project"].split(".")[0]
        weeks = row["weeks"]
        scale = max(1, *weeks)
        ref = Fraction(sum(weeks[:2]), 2)
        bars = "".join(
            f'<li><span>W{i+1}</span><span class="track" aria-hidden="true">'
            f'<span class="bar" style="width:{n/scale*100:.6f}%"></span></span>'
            f'<strong>{n:,}</strong></li>' for i, n in enumerate(weeks))
        count = sum(row["id"] in p["matches"] for p in profiles)
        cards.append(f'<section class="card" id="{key}"><h2><span lang="{lang}">{labels[row["id"]]}</span> · {lang.upper()}</h2>'
                     f'<p><strong>{count} of {len(profiles)} profiles matched.</strong> Earlier mean: {float(ref):,.1f}.</p>'
                     f'<p class="muted">Scale: 0–{scale:,} requests (this title only).</p><ol class="bars" aria-label="Exact weekly request counts">{bars}</ol></section>')
    table = "".join(
        f'<tr><td>{p["floor_each_earlier_week"]}</td><td>{p["quiet_max_fraction"]}</td>'
        f'<td>{p["recovery_min_fraction"]}</td><td>{p["eligible"]}</td><td>{p["quiet"]}</td><td>'
        + (", ".join(f'<a href="#{escape(key, quote=True)}">{labels[key]}</a>' for key in p["matches"]) or "None")
        + '</td></tr>' for p in profiles)
    ranges = "; ".join(
        f'W{i+1}: {historical.START+timedelta(days=i*7):%d %b}–{historical.START+timedelta(days=i*7+6):%d %b}'
        for i in range(5))
    evidence = '<p><strong>SYNTHETIC TEST FIXTURE — not upstream evidence.</strong></p>'
    if receipt is not None:
        evidence = (f'<p>Runtime-reported retrieval: {escape(receipt["sources"][0]["requested_at"])} to '
                    f'{escape(receipt["sources"][-1]["retrieved_at"])}. Replay checks consistency, not upstream authenticity.</p>'
                    f'<p><a href="{ARTIFACT}">Original Actions ZIP (GitHub sign-in may be required)</a>. '
                    'Provider expiry: 4 January 2027, 21:18 UTC. Durable retention not established here.</p>'
                    f'<p>ZIP SHA-256: <code>{ZIP_SHA}</code><br>Report SHA-256: <code>{REPORT_SHA}</code></p>')
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>Dayflare · Historical quiet-recovery experiment</title><style>'
            '*{box-sizing:border-box}body{margin:0;background:#f4f7fa;color:#17283b;font:1rem/1.5 system-ui}'
            'main{max-width:64rem;margin:auto;padding:1rem}h1{line-height:1.15}h2{font-size:1.15rem;overflow-wrap:anywhere}'
            '.outcome,.card,section{background:white;border:1px solid #bbcbd9;border-radius:.75rem;padding:1rem;margin:1rem 0}'
            '.outcome{border-left:5px solid #164c85}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,26rem),1fr));gap:1rem}'
            '.card{margin:0;min-width:0}.bars{list-style:none;padding:0}.bars li{display:grid;grid-template-columns:2rem minmax(0,1fr) 6rem;gap:.5rem;align-items:center;margin:.45rem 0}'
            '.track{background:#e2e8ef;border-radius:.2rem;height:.8rem;overflow:hidden}.bar{display:block;background:#164c85;height:100%}'
            '.muted{color:#42566b}strong{font-variant-numeric:tabular-nums}.scroll{overflow-x:auto}'
            'table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:.45rem;border-bottom:1px solid #bbcbd9}'
            'a{color:#164c85}:focus-visible{outline:3px solid #164c85;outline-offset:2px}code{overflow-wrap:anywhere}'
            '</style><main><h1>Can attention recover after quiet weeks?</h1>'
            f'<p>{report["observation_start"]} – {report["observation_end"]} UTC · {len(rows)} selected title queries · {report["daily_observations"]} daily request counts · historical, not live.</p>'
            f'<div class="outcome" id="quiet-outcome"><strong>{matching} of {len(profiles)} experimental profiles found a match.</strong> '
            f'{len(matched)} of {len(rows)} selected title queries matched at least one profile.</div>'
            '<p>Both earlier weeks must reach the floor; their mean is the reference. Both middle weeks must be at or below the quiet fraction. '
            'The last week must exceed both middle weeks and reach the recovery fraction.</p>'
            '<p>Selected event-adjacent and contrast cases, not representative. Requests, not people. No causal inference, historical page-ID continuity, equivalent language pairs or validated lifecycle labels. Thresholds remain unfrozen.</p>'
            + ('<p><strong>UNPUBLISHED candidate · runtime-reported source.</strong></p>' if receipt is not None else '<p><strong>SYNTHETIC TEST FIXTURE</strong></p>')
            + f'<p>{ranges} (2024 UTC).</p><p>Bar lengths use each title’s own scale; compare exact counts, not bar lengths across cards.</p>'
            '<div class="cards">' + "".join(cards) + '</div>'
            '<section><h2>All twelve experimental profiles</h2><p id="scroll-guide">Focus the table region and use arrow keys to scroll sideways on narrow screens.</p>'
            '<div class="scroll" tabindex="0" role="region" aria-label="Profile results" aria-describedby="scroll-guide"><table>'
            '<caption>Activity floor, quiet and recovery fractions, and matched title queries</caption><thead><tr>'
            '<th scope="col">Floor</th><th scope="col">Quiet max</th><th scope="col">Recovery min</th><th scope="col">Eligible</th>'
            '<th scope="col">Quiet</th><th scope="col">Matches</th></tr></thead><tbody>' + table + '</tbody></table></div></section>'
            '<section><h2>Evidence and limits</h2>' + evidence +
            '<p><a href="https://github.com/drevendev/Dayflare">Source and feedback on GitHub</a></p></section></main></html>')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.archive.open("rb") as source:
        html = build(source.read(4698))
    with args.output.open("x", encoding="utf-8") as target:
        target.write(html)


if __name__ == "__main__":
    main()
