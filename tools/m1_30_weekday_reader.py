"""Read the exact #500 matched-weekday CSV as a dated, offline HTML report."""
import argparse
import csv
from fractions import Fraction
from hashlib import sha256
from html import escape
from io import StringIO
from pathlib import Path

PIN = 'cc8e89f898de942e09678c762c9ea415b0dba211de7de455e842ef9a00bb9b0f'
DAYS = ('none', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')
METRICS = {'median': 'Prior four-week median', 'previous_week': 'Previous week'}


def load(raw):
    if sha256(raw).hexdigest() != PIN:
        raise ValueError('weekday CSV SHA-256 mismatch; regenerate the exact #500 output')
    return list(csv.DictReader(StringIO(raw.decode('utf-8'), newline='')))


def render(rows):
    panels = {}
    for r in rows:
        key = r['project_page_id']
        identity = (r['title'], r['subject'])
        meta, grid = panels.setdefault(key, (identity, {}))
        cell = (r['metric'], r['omitted_utc_weekday'])
        if identity != meta or cell in grid:
            raise ValueError('duplicate cell or inconsistent identity')
        a, b = Fraction(r['earlier_delta']), Fraction(r['later_delta'])
        expected = 'opposite' if a*b < 0 else 'zero_transition' if (a == 0) != (b == 0) else 'same'
        if r['status'] != expected:
            raise ValueError('inconsistent direction status')
        grid[cell] = (str(a), str(b), expected)
    cells = {(m, d) for m in METRICS for d in DAYS}
    if len(panels) != 30 or any(set(g) != cells for _, g in panels.values()):
        raise ValueError('expected complete 30-title scenario grid')

    def counts(grid, m):
        return grid[m, 'none'][2] == 'opposite', sum(grid[m, d][2] == 'opposite' for d in DAYS[1:])

    def label(full, n):
        if full:
            return 'Stable across omissions' if n == 7 else 'Sensitive to omission'
        return 'Omission-only reversal' if n else 'No strict reversal'

    def card(m):
        stats = [counts(g, m) for _, g in panels.values()]
        full = sum(f for f, n in stats)
        robust = sum(f and n == 7 for f, n in stats)
        extra = sum(not f and n > 0 for f, n in stats)
        return (f'<section class="tile"><h2>{METRICS[m]}</h2><p class="number">{robust} / {full}</p>'
                f'<p>Full-window reversals stable across all seven omissions</p>'
                f'<p>{full-robust} sensitive · {extra} omission-only</p></section>')

    parts = ['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
             '<title>Dayflare — weekday reversal sensitivity</title>',
             '<style> *{box-sizing:border-box} body{margin:0;background:#f4f6fa;color:#172840;font:16px/1.5 system-ui,sans-serif} main{max-width:980px;margin:auto;padding:20px} h1{font-size:clamp(1.65rem,5vw,2.4rem);line-height:1.15;margin:12px 0} h2{font-size:1.1rem} p{margin:.5em 0} .eyebrow{font-weight:700;color:#335e72;letter-spacing:.07em;text-transform:uppercase;font-size:.8rem} .tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:12px;margin:20px 0} .tile,article{background:white;border:1px solid #ccd5e2;border-radius:12px;padding:14px;min-width:0} .number{font-size:2rem;font-weight:750;color:#165d5b} .muted{color:#42546b} article{margin:10px 0;overflow-wrap:anywhere} summary{padding:10px 0;min-height:44px;cursor:pointer;font-weight:650} summary:focus-visible,a:focus-visible{outline:3px solid #126b9a;outline-offset:3px} details[open] > table{margin-top:8px} table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:.88rem} th,td{padding:7px 3px;text-align:left;border-bottom:1px solid #d5dce7;overflow-wrap:anywhere} th{color:#304a62} code{overflow-wrap:anywhere} .status{font-weight:650} .opposite{color:#075b50} .zero_transition{color:#854a17} a{color:#135c83} @media(max-width:400px){main{padding:12px} article{padding:10px} table{font-size:.77rem}} </style>',
             '<main><p class="eyebrow">Dayflare · historical offline diagnostic</p><h1>Does a reversal survive removing one weekday?</h1>',
             '<p>30 selected EN/RU Wikipedia title histories · 18 Oct–21 Nov and 4 Nov–8 Dec 2026 UTC. The windows share 18 days; they are not independent samples.</p>',
             '<p class="muted">A strict reversal means opposite nonzero signed changes between the two windows. Each omission removes the same actual UTC weekday from all ten weeks (five per window). Compare seven-day totals with seven-day totals, and six-day totals with six-day totals. Requests, not people; no lifecycle classification or confidence estimate. Not a public deployment.</p>',
             '<div class="tiles">', *(card(m) for m in METRICS), '</div>',
             '<h2>Explore all 30 histories</h2><p>Open a metric to inspect exact signed request differences for all eight scenarios. Fractions are exact; a zero transition is separate from a reversal.</p>']
    def order(item):
        key, (_, g) = item
        return (-sum(counts(g,m)[0] for m in METRICS), -sum(counts(g,m)[1] for m in METRICS), key)
    for key, ((title, subject), grid) in sorted(panels.items(), key=order):
        parts.append(f'<article><h2>{escape(title)}</h2><p class="muted">{escape(key)} · {escape(subject)}</p>')
        for m, name in METRICS.items():
            full, n = counts(grid, m)
            parts.append(f'<details><summary>{name}: {label(full,n)} ({n}/7 omissions)</summary><table><caption>{name} — exact signed request differences</caption><thead><tr><th scope="col">Omit UTC</th><th scope="col">Nov 21</th><th scope="col">Dec 8</th><th scope="col">Status</th></tr></thead><tbody>')
            for d in DAYS:
                a,b,s = grid[m,d]
                parts.append(f'<tr><th scope="row">{"None (7 days)" if d == "none" else d}</th><td>{escape(a)}</td><td>{escape(b)}</td><td class="status {s}">{s.replace("_", " ")}</td></tr>')
            parts.append('</tbody></table></details>')
        parts.append('</article>')
    parts.extend(('<h2>Evidence and reproduction</h2><p>Source: <a href="https://github.com/drevendev/Dayflare/pull/500">Dayflare #500</a>, using Wikimedia title-scoped all-access/user counts. The original source windows and comparison remain unchanged.</p>',
                  f'<p>Exact CSV SHA-256: <code>{PIN}</code></p><p><a href="https://github.com/drevendev/Dayflare/blob/master/docs/M1_30_REVERSAL_FLOORS.md">Reproduction guide</a></p></main></html>'))
    return '\n'.join(parts).encode('utf-8')


def main(argv=None):
    from .m1_30_signal_csv import _write_new_csv
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args(argv)
    _write_new_csv(args.destination, render(load(args.source.read_bytes())))


if __name__ == '__main__':
    main()
