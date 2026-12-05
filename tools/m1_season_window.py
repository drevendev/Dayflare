"""Bounded weekday-aligned historical title-window comparison, not seasonality proof."""
import argparse
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import time

from . import m1_weekday_sensitivity as weekday
from . import rolling_pageview_source as transport

PAGES = (
    ("en.wikipedia", 4444, "Bandy"),
    ("ru.wikipedia", 125662, "Хоккей с мячом"),
    ("en.wikipedia", 316480, "Angband (video game)"),
    ("ru.wikipedia", 2214990, "Angband"),
)
OFFSETS = (104, 52, 0)
VERSION = "matched-historical-title-windows-v1"


def window(offset):
    if offset not in OFFSETS:
        raise ValueError("unapproved historical window")
    start = weekday.SIGNAL_START - timedelta(weeks=offset)
    return start, start + timedelta(days=34)


def current_counts(raw):
    # Reuse the complete cohort, date/order and immutable HTML digest gate.
    weekday.extract(raw, "dec1-signal")
    text = raw.decode("utf-8")
    result = {}
    for project, pid, title in PAGES:
        key = f'detail-{project.replace(".", "-")}-{pid}'
        pattern = rf'<tr id="day-{key}-(\d{{4}}-\d{{2}}-\d{{2}})"><th scope="row">([^<]+)</th><td>([\d,]+)</td></tr>'
        rows = re.findall(pattern, text)
        if len(rows) != 35:
            raise ValueError("incomplete pinned title history")
        result[(project, pid)] = [int(n.replace(",", "")) for _, _, n in rows]
    return result


def summarize(counts):
    if len(counts) != 35 or any(type(n) is not int or not 0 <= n < 2**53 for n in counts):
        raise ValueError("expected 35 complete integer counts")
    weeks = [sum(counts[i:i+7]) for i in range(0, 35, 7)]
    median = Fraction(sum(sorted(weeks[:4])[1:3]), 2)
    return {"weekly": weeks, "latest": weeks[-1], "prior_median_exact": str(median),
            "median_delta_exact": str(weeks[-1] - median),
            "adjacent_delta": weeks[-1] - weeks[-2],
            "relative_lift_exact": str((weeks[-1] - median) / median) if median else None}


def compare(current, historical):
    expected = {(project, pid, offset) for project, pid, _ in PAGES for offset in OFFSETS[:-1]}
    if set(historical) != expected or set(current) != {(p, i) for p, i, _ in PAGES}:
        raise ValueError("incomplete or unexpected cohort")
    rows = []
    for project, pid, title in PAGES:
        windows = []
        for offset in OFFSETS:
            start, end = window(offset)
            counts = current[(project, pid)] if offset == 0 else historical[(project, pid, offset)]
            windows.append({"offset_weeks": offset, "start": start.isoformat(), "end": end.isoformat(),
                            **summarize(counts)})
        rows.append({"project": project, "observed_current_page_id": pid, "title": title, "windows": windows})
    return {"method": VERSION, "source_html_sha256": weekday.SIGNAL_PIN,
            "source": weekday.SIGNAL_ROUTE, "scope": "title-scoped requests; historical page identity unknown",
            "rows": rows}


def render(report):
    sections = []
    for row in report["rows"]:
        edition = row["project"].split(".")[0]
        body = "".join(f'<tr><th scope="row">{w["start"]} to {w["end"]}</th>'
                       f'<td>{w["latest"]:,}</td><td>{w["prior_median_exact"]}</td>'
                       f'<td>{w["median_delta_exact"]}</td><td>{w["adjacent_delta"]}</td></tr>'
                       for w in row["windows"])
        link = report["source"] + f'#detail-{edition}-wikipedia-{row["observed_current_page_id"]}'
        sections.append(f'<section><h2><span lang="{edition}">{escape(row["title"])}</span> · {edition.upper()}</h2>'
                        '<div class="table-wrap" tabindex="0" role="region" aria-label="Historical windows"><table>'
                        '<caption>Latest seven-day counts and local comparisons</caption><thead><tr>'
                        '<th scope="col">35-day UTC window</th><th scope="col">Latest week</th>'
                        '<th scope="col">Prior median</th><th scope="col">Median delta</th>'
                        '<th scope="col">Prior week delta</th></tr></thead><tbody>'
                        + body + '</tbody></table></div>'
                        f'<p><a href="{link}">Inspect current atlas history</a></p></section>')
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Dayflare · Historical windows</title><style>body{margin:0;background:#f4f7fa;color:#17283b;font:1rem/1.5 system-ui}'
            'main{max-width:60rem;margin:auto;padding:1rem}section{background:white;border:1px solid #bbcbd9;border-radius:.75rem;padding:1rem;margin:1rem 0}'
            '.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}'
            'th,td{text-align:left;padding:.5rem;border-bottom:1px solid #bbcbd9}a{color:#164c85}:focus-visible{outline:3px solid #164c85;outline-offset:2px}</style>'
            '<main><h1>Does a change recur near the same time of year?</h1>'
            '<p>Four selected EN/RU title histories · three 35-day windows ending near 1 December, shifted by exactly 52 and 104 weeks to align weekdays.</p>'
            '<p>Compare each latest week with its own preceding four weeks. Calendar dates differ slightly. These are title-scoped requests, not people. '
            'Historical page-ID continuity, annual seasonality, causal explanations and lifecycle labels are not established. Angband is a contrast example, not a validated negative control.</p>'
            + "".join(sections) + '<p><a href="https://github.com/drevendev/Dayflare">Source and feedback on GitHub</a></p></main></html>\n')


def collect(reader, destination, *, fetch=transport.fetch_once, pause=time.sleep):
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise ValueError("destination already exists")
    raw_reader = Path(reader).read_bytes()
    current = current_counts(raw_reader)
    sources, bodies, historical = [], {}, {}
    for project, pid, title in PAGES:
        for offset in OFFSETS[:-1]:
            if sources:
                pause(transport.MIN_SPACING_SECONDS)
            start, end = window(offset)
            url = transport.endpoint(project, title, start, end)
            requested = datetime.now(timezone.utc).isoformat()
            response = fetch(url)
            if response.status != 200:
                raise ValueError("non-successful historical response")
            page = {"project": project, "page_id": pid, "title": title}
            counts = transport.parse_pageviews(response.body, page, start, end)
            name = f'{project}-{pid}-{offset}weeks.json'
            historical[(project, pid, offset)] = [row["views"] for row in counts]
            bodies[name] = response.body
            sources.append({"file": name, "endpoint": url, "project": project, "title": title,
                            "observed_current_page_id": pid, "offset_weeks": offset,
                            "start": start.isoformat(), "end": end.isoformat(),
                            "requested_at": requested, "retrieved_at": datetime.now(timezone.utc).isoformat(),
                            "http_status": response.status, "body_sha256": sha256(response.body).hexdigest(),
                            "body_bytes": len(response.body), "wire_sha256": response.wire_sha256,
                            "wire_bytes": response.wire_bytes, "content_encoding": response.content_encoding})
    report = compare(current, historical)
    outputs = {"report.json": (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode(),
               "report.html": render(report).encode()}
    receipt = {"schema": "dayflare.historical-title-windows-evidence.v1",
               "status": "UNPUBLISHED_RUNTIME_REPORTED_NOT_INDEPENDENTLY_AUTHENTICATED",
               "source_html_sha256": weekday.SIGNAL_PIN, "historical_days": 280, "retained_current_days": 140,
               "sources": sources, "outputs": {name: sha256(raw).hexdigest() for name, raw in outputs.items()}}
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as scratch:
        stage = Path(scratch) / "bundle"
        stage.mkdir()
        for name, raw in {**bodies, **outputs}.items():
            (stage / name).write_bytes(raw)
        (stage / "atlas.html").write_bytes(raw_reader)
        (stage / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if destination.exists() or destination.is_symlink():
            raise ValueError("destination appeared during collection")
        stage.rename(destination)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reader", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(collect(args.reader, args.destination), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
