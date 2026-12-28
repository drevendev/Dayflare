"""Build an offline, source-verified reader of adjacent-week daily differences."""
from __future__ import annotations

import argparse
from html import escape
from pathlib import Path

from .m1_30_adjacent_days import render as render_csv

CSS = '''*{box-sizing:border-box}body{margin:0;background:#f4f6f8;color:#142536;font:16px/1.5 system-ui,sans-serif}main{max-width:960px;margin:auto;padding:clamp(12px,4vw,36px)}h1{line-height:1.15}p{overflow-wrap:anywhere}label{display:grid;gap:4px}input,select{font:inherit;padding:10px;max-width:100%;border:1px solid #8499a8;border-radius:6px;color:inherit;background:white}.controls{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:20px 0}.controls label{min-width:0}.controls input,.controls select{width:100%;min-width:0}@media(max-width:600px){.controls{grid-template-columns:minmax(0,1fr)}}details{background:white;border:1px solid #bdcbd5;border-radius:10px;margin:10px 0;padding:12px}summary{cursor:pointer;min-height:44px;padding:8px 0;font-weight:650;overflow-wrap:anywhere}.meta{display:block;font-weight:400;color:#425b70}.chart{display:grid;gap:6px;margin:12px 0}.line{display:grid;grid-template-columns:52px minmax(0,1fr) 84px;gap:5px;align-items:center;font-size:.85rem}.track{position:relative;background:#edf1f4;height:14px}.track:before{content:'';position:absolute;left:50%;height:100%;border-left:1px solid #778899}.bar{position:absolute;height:100%;width:var(--w)}.pos{left:50%;background:#237956}.neg{right:50%;background:#ac4352}.number{text-align:right;font-variant-numeric:tabular-nums}table{width:100%;table-layout:fixed;border-collapse:collapse;font-size:.85rem}th,td{padding:7px 3px;text-align:right;border-bottom:1px solid #d5dfe6;overflow-wrap:anywhere}th:first-child,td:first-child{text-align:left;width:29%}caption{text-align:left;font-weight:bold}a{color:#194f87}:focus-visible{outline:3px solid #1069c0;outline-offset:3px}[hidden]{display:none!important}.skip{position:absolute;top:-200px;left:12px}.skip:focus{top:12px;background:white;padding:8px;z-index:2}'''
JS = '''const q=document.querySelector('#q'),e=document.querySelector('#edition'),d=document.querySelector('#direction'),cards=[...document.querySelectorAll('details[data-key]')];function filter(){let n=0;for(const c of cards){const ok=c.dataset.search.includes(q.value.trim().toLowerCase())&&(!e.value||c.dataset.edition===e.value)&&(!d.value||c.dataset.direction===d.value);c.hidden=!ok;if(ok)n++}document.querySelector('#status').textContent=n+' of '+cards.length+' article histories';document.querySelector('#empty').hidden=n!==0}for(const el of [q,e,d])el.addEventListener('input',filter);document.querySelector('#controls').hidden=false;filter();'''


def signed(n):
    return f'{n:+,}' if n else '0'


def render_html(candidate, receipt, *, historical_edition=False):
    """Use the same validated dates, identity and counts as the accepted CSV."""
    render_csv(candidate, receipt)  # Reject invalid input with the canonical exporter.
    cards = []
    for row, source in zip(candidate['series'], receipt['sources'], strict=True):
        key = f"{row['project']}:{row['page_id']}"
        edition = row['project'].split('.')[0]
        previous, latest = row['daily'][21:28], row['daily'][28:35]
        pairs = [(a, b, b['views'] - a['views']) for a, b in zip(previous, latest, strict=True)]
        old, new = sum(a['views'] for a in previous), sum(b['views'] for b in latest)
        delta = new - old
        direction = 'gain' if delta > 0 else 'loss' if delta < 0 else 'flat'
        scale = max(1, max(abs(n) for _, _, n in pairs))
        chart, table = [], []
        for a, b, n in pairs:
            sign = 'pos' if n >= 0 else 'neg'
            chart.append(f'<div class="line"><span>{escape(b["date"][5:])}</span><div class="track"><span class="bar {sign}" style="--w:{abs(n)/scale*50:.5f}%"></span></div><span class="number">{signed(n)}</span></div>')
            table.append(f'<tr><th scope="row">{escape(a["date"][5:])} → {escape(b["date"][5:])}</th><td>{a["views"]:,}</td><td>{b["views"]:,}</td><td>{signed(n)}</td></tr>')
        title, subject = row['title'], source['subject']
        search = escape(f'{title} {subject} {key}'.lower(), quote=True)
        cards.append(f'''<details id="{escape(key.replace(':','-'), quote=True)}" data-key="{escape(key, quote=True)}" data-search="{search}" data-edition="{escape(edition, quote=True)}" data-direction="{direction}"><summary>{escape(title)} · {signed(delta)}<span class="meta">{escape(edition.upper())} · {escape(subject)} · {old:,} → {new:,} requests</span></summary><div class="chart" aria-hidden="true">{''.join(chart)}</div><p>Title-specific scale: ±{scale:,} requests. Seven matched days sum to {signed(delta)}.</p><table><caption>Matched UTC dates (MM-DD)</caption><thead><tr><th scope="col">Date pair</th><th scope="col">Prior</th><th scope="col">Latest</th><th scope="col">Change</th></tr></thead><tbody>{''.join(table)}</tbody><tfoot><tr><th scope="row">Total</th><td>{old:,}</td><td>{new:,}</td><td>{signed(delta)}</td></tr></tfoot></table><p>Source identity: {escape(key)} · response SHA-256: <code>{escape(source['body_sha256'])}</code></p></details>''')
    days = candidate['series'][0]['daily']
    dates = f"{days[21]['date']}–{days[27]['date']} vs {days[28]['date']}–{days[34]['date']} UTC"
    html = f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Dayflare · Daily contributions</title><style>{CSS}</style><body><a class="skip" href="#histories">Skip to article histories</a><main><header><p>Dayflare / Offline candidate · not published</p><h1>What changed during the week?</h1><p>{escape(dates)}. Open an article to see how its seven matched days contribute to the weekly difference.</p><p>30 selected EN/RU title histories · 210 exact day pairs · retrieved {escape(receipt['retrieved_at'])}. Title-scoped requests, not unique people, a representative ranking, median attribution or causes.</p></header><section id="controls" class="controls" hidden aria-label="Filter article histories"><label>Search<input id="q" type="search"></label><label>Edition<select id="edition"><option value="">All editions</option><option value="en">English</option><option value="ru">Russian</option></select></label><label>Weekly change<select id="direction"><option value="">All changes</option><option value="gain">Increase</option><option value="loss">Decrease</option><option value="flat">Unchanged</option></select></label></section><h2 id="histories" tabindex="-1">Article histories</h2><p id="status" role="status">30 article histories</p><p id="empty" hidden>No matching histories. Change or clear the filters.</p>{''.join(cards)}<footer><h2>Evidence and limitations</h2><p>Wikimedia Analytics API: daily, all-access/user. Upstream transport is runtime-reported, not independently authenticated. Dataset: {escape(candidate['dataset_id'])}; method: {escape(candidate['method_version'])}; candidate SHA-256: <code>{escape(receipt['candidate_sha256'])}</code>.</p><p><a href="https://github.com/drevendev/Dayflare">Source and feedback on GitHub</a></p></footer></main><script>{JS}</script></body></html>'''.encode('utf-8')
    if not historical_edition:
        return html
    # Keep historical offline outputs byte-for-byte; only the dated web variant
    # gets the native sibling CSV link and non-live publication copy.
    old = b'Dayflare / Offline candidate \xc2\xb7 not published'
    new = b'Dayflare / Historical snapshot \xc2\xb7 not a live feed'
    link = (f'<p><a id="adjacent-csv" href="adjacent-days-30-{escape(days[34]["date"], quote=True)}.csv" '
            'download>Download the 210 matched day pairs (CSV)</a></p>').encode('utf-8')
    if html.count(old) != 1 or html.count(b'</header>') != 1:
        raise ValueError('unexpected adjacent reader publication copy')
    return html.replace(old, new).replace(b'</header>', link + b'</header>')


def export(source, destination, original_pin, *, capsule_pin=None, historical_edition=False):
    from .m1_30_source_capsule import extract_source_members, unpack, _write_new_capsule
    from .m1_30_signal_csv import _load_verified_members

    members = (extract_source_members(source, original_pin) if capsule_pin is None
               else unpack(source, capsule_pin, original_pin))
    result = render_html(*_load_verified_members(members), historical_edition=historical_edition)
    _write_new_capsule(destination, result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--original-sha256', required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--original-zip', action='store_true')
    mode.add_argument('--capsule-sha256')
    parser.add_argument('--historical-edition', action='store_true', help='dated web candidate, not deployment')
    args = parser.parse_args(argv)
    export(args.source, args.destination, args.original_sha256, capsule_pin=args.capsule_sha256,
           historical_edition=args.historical_edition)


if __name__ == '__main__':
    main()
