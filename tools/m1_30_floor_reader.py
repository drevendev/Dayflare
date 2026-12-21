"""Read the pinned joint-reversal floor sweep offline, without JavaScript."""
import argparse
import csv
from hashlib import sha256
from html import escape
from io import StringIO
from pathlib import Path

from . import m1_30_joint_weekday as joint

DEFAULT_FLOORS = (0, 25, 50, 100, 200)
CATEGORIES = (
    ('stable', 'Stable across all eight'),
    ('full_sensitive', 'Full-window sensitive'),
    ('omission_only', 'Omission only'),
    ('none', 'None qualifying'),
)
SCENARIOS = ('full', *joint.DAYS[1:])
STYLE = '''*{box-sizing:border-box}body{margin:0;background:#f3f6fa;color:#19283b;font:16px/1.5 system-ui,sans-serif}main{max-width:980px;margin:auto;padding:clamp(12px,3vw,30px)}h1{font-size:clamp(1.7rem,5vw,2.7rem);line-height:1.15;margin:.3em 0}h2{font-size:1.25rem;margin:.5em 0}p{margin:.5em 0}.muted{color:#42546b;overflow-wrap:anywhere}nav ul{display:flex;flex-wrap:wrap;gap:8px;list-style:none;padding:0}a{color:#14539c}nav a{display:flex;align-items:center;padding:8px 12px;min-height:44px;background:white;border:1px solid #bdcadd;border-radius:8px;font-weight:650}a:focus-visible,summary:focus-visible{outline:3px solid #14539c;outline-offset:3px}section{background:white;border:1px solid #cbd5e1;border-radius:12px;padding:14px;margin:12px 0;scroll-margin-top:12px;min-width:0}.bar{height:16px;display:flex;background:#e2e8f0;border-radius:5px;overflow:hidden}.stable{background:#166a68}.full_sensitive{background:#4b6ca8}.omission_only{background:#9e702e}.none{background:#dce3eb}.counts{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin:12px 0}.counts div{border-top:4px solid #dce3eb;padding:6px 0;overflow-wrap:anywhere}.counts .stable-key{border-color:#166a68}.counts .full_sensitive-key{border-color:#4b6ca8}.counts .omission_only-key{border-color:#9e702e}.counts dt{font-size:.87rem}.counts dd{font-size:1.5rem;font-weight:700;margin:0;font-variant-numeric:tabular-nums}summary{cursor:pointer;min-height:44px;padding:10px 0;font-weight:650}table{width:100%;border-collapse:collapse;table-layout:fixed;margin:12px 0}caption{text-align:left;font-weight:650;padding:4px 0}th,td{text-align:left;border-bottom:1px solid #dbe2ea;padding:6px;overflow-wrap:anywhere}td{text-align:right;font-variant-numeric:tabular-nums}code{overflow-wrap:anywhere}@media(min-width:650px){.counts{grid-template-columns:repeat(4,minmax(0,1fr))}}'''


def render_html(raw, *, floors=DEFAULT_FLOORS):
    # The canonical sweep owns all calculations and validates the input pin.
    sweep = joint.render_floor_sweep(raw, floors=floors)
    rows = list(csv.DictReader(StringIO(sweep.decode('utf-8'), newline='')))
    nav, panels = [], []
    for row in rows:
        floor = int(row['absolute_floor_requests'])
        nav.append(f'<li><a href="#floor-{floor}">{floor} requests</a></li>')
        counts = [(key, label, int(row[key])) for key, label in CATEGORIES]
        # Flex weights avoid rounded widths and maintain an identical 30-history scale.
        bars = ''.join(f'<span class="{key}" style="flex:{count}"></span>'
                       for key, _, count in counts)
        labels = ''.join(f'<div class="{key}-key"><dt>{label}</dt><dd data-category="{key}">{count}</dd></div>'
                         for key, label, count in counts)
        scenarios = ''.join(f'<tr><th scope="row">{"Full (7 days)" if day == "full" else day}</th>'
                            f'<td data-scenario="{day}">{int(row[day])}</td></tr>' for day in SCENARIOS)
        panels.append(f'<section id="floor-{floor}"><h2>{floor} requests minimum</h2>'
                      f'<div class="bar" aria-hidden="true">{bars}</div><dl class="counts">{labels}</dl>'
                      '<details><summary>Inspect all eight scenario counts</summary>'
                      '<table><caption>Histories with qualifying joint reversals</caption>'
                      '<thead><tr><th scope="col">UTC weekday omitted</th><th scope="col">Histories</th></tr></thead>'
                      f'<tbody>{scenarios}</tbody></table></details><p><a href="#cutoffs">Back to cutoffs</a></p></section>')
    first = rows[0]
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>Dayflare — joint reversal floors</title><style>{STYLE}</style></head><body><main>'
            '<header><p class="muted">Dayflare · historical offline diagnostic · not a public deployment</p>'
            '<h1>How does a minimum change alter joint reversals?</h1>'
            '<p>30 selected EN/RU Wikipedia title histories · 18 October–21 November and 4 November–8 December 2026 UTC. The windows share 18 days and are not independent samples.</p>'
            '<p>Both signed measures (prior-four-week median and preceding week) must reverse strictly between windows; all four absolute deltas must reach the chosen cutoff in the same scenario. Zero means no magnitude floor, not a zero-sign reversal.</p></header>'
            '<nav id="cutoffs" aria-label="Exploratory cutoffs"><h2>Compare cutoffs</h2><ul>'+''.join(nav)+'</ul></nav>'
            '<p class="muted">Each bar represents the same 30 histories. Stable means all eight scenarios; full-sensitive means the full window but not all omissions; omission-only excludes the full window. None qualifying does not mean unchanged attention.</p>'
            +''.join(panels)+ '<section><h2>Evidence and limits</h2>'
            '<p>Mon–Sun omit the same UTC weekday from all ten weeks. Six-day and seven-day totals are not normalized. Cutoffs are exploratory, not recommendations, probabilities, confidence intervals, forecasts or lifecycle labels. Title requests are not people or causal explanations; the cohort is not representative.</p>'
            f'<p>Input CSV SHA-256: <code>{escape(first["source_csv_sha256"])}</code></p>'
            f'<p>Aggregate sweep CSV SHA-256: <code>{sha256(sweep).hexdigest()}</code></p>'
            '<p>Methods: joint-matched-weekday-reversal-v1 (zero); joint-matched-weekday-absolute-floor-v1 (positive).</p>'
            '<p><a href="https://github.com/drevendev/Dayflare/blob/master/docs/M1_30_REVERSAL_FLOORS.md">Source, CSV and reproduction guide</a></p></section></main></body></html>').encode('utf-8')


# The hosted candidate deliberately retains every calculation and chart byte.
HOSTED_SWEEP_ROUTE = 'joint-floors-30-2026-12-08.csv'
HOSTED_COPY = (
    ('Dayflare · historical offline diagnostic · not a public deployment',
     'Dayflare · dated historical diagnostic · not a live feed'),
    ('<p><a href="https://github.com/drevendev/Dayflare/blob/master/docs/M1_30_REVERSAL_FLOORS.md">',
     f'<p><a id="download-floor-sweep" href="{HOSTED_SWEEP_ROUTE}" download>Download the five-cutoff sweep (CSV)</a> · '
     '<a href="./">Back to Dayflare atlas</a></p><p><a href="https://github.com/drevendev/Dayflare/blob/master/docs/M1_30_REVERSAL_FLOORS.md">'),
)


def render_hosted_html(raw):
    """Build the fixed five-cutoff historical candidate for a root-level Pages route."""
    result = render_html(raw)
    for before, after in HOSTED_COPY:
        before, after = before.encode('utf-8'), after.encode('utf-8')
        if result.count(before) != 1:
            raise ValueError('Historical copy anchor changed')
        result = result.replace(before, after)
    return result


def main(argv=None):
    from .m1_30_signal_csv import _write_new_csv
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    edition = parser.add_mutually_exclusive_group()
    edition.add_argument('--floors', type=int, nargs='+', default=DEFAULT_FLOORS)
    edition.add_argument('--historical-edition', action='store_true',
                         help='Fixed five-cutoff hosted candidate; not a deployment')
    args = parser.parse_args(argv)
    raw = args.source.read_bytes()
    result = render_hosted_html(raw) if args.historical_edition else render_html(raw, floors=args.floors)
    _write_new_csv(args.destination, result)


if __name__ == '__main__':
    main()
