"""Present the source-verified comparison CSV as an offline, no-JS reader."""
import csv
from datetime import date, timedelta
from hashlib import sha256
from html import escape
from io import StringIO


def render_html(comparison: bytes) -> bytes:
    """Consume only the bytes returned by render_comparison, not arbitrary uploads."""
    rows = list(csv.DictReader(StringIO(comparison.decode('utf-8'), newline='')))
    if len(rows) != 30 or len({r['project_page_id'] for r in rows}) != 30:
        raise ValueError('expected 30 unique comparison rows')
    groups = [
        ('both', 'Both directions changed', ('1', '1')),
        ('median', 'Only median direction changed', ('1', '0')),
        ('previous', 'Only previous-week direction changed', ('0', '1')),
        ('neither', 'Neither direction changed', ('0', '0')),
    ]
    def flags(r):
        return r['median_sign_changed'], r['previous_week_sign_changed']
    if any(flags(r) not in {g[2] for g in groups} for r in rows):
        raise ValueError('invalid comparison flags')
    def e(v):
        return escape(str(v), quote=True)
    first = rows[0]
    def window(prefix):
        return e(first[prefix + '_start']) + ' – ' + e(first[prefix + '_end'])
    def week(prefix):
        end = date.fromisoformat(first[prefix + '_end'])
        return str(end - timedelta(days=6)) + ' – ' + str(end)
    def card(r):
        # The CSV may have a protective apostrophe before spreadsheet formulas.
        # Keep the exact exported title rather than guessing whether it was inserted.
        items = []
        for label, field in [('Final-week requests', 'last_week'),
                             ('Delta vs prior-four-week median', 'median_delta'),
                             ('Delta vs preceding week', 'previous_week_delta')]:
            items.append(f'<tr><th scope="row">{label}</th><td>{e(r["earlier_"+field])}</td><td>{e(r["later_"+field])}</td></tr>')
        return (f'<article><h3>{e(r["title"])}</h3><p class="muted">{e(r["project_page_id"])} · {e(r["subject"])}</p>'
                '<table><thead><tr><th scope="col">Metric</th><th scope="col">Earlier</th><th scope="col">Later</th></tr></thead>'
                '<tbody>'+''.join(items)+'</tbody></table>'
                f'<p class="muted">Shared days: {e(r["overlap_days"])} · Shared requests: {e(r["overlap_requests"])}</p></article>')
    nav, sections = [], []
    for key, label, pair in groups:
        members = [r for r in rows if flags(r) == pair]
        nav.append(f'<li><a href="#{key}">{label} <strong>{len(members)}</strong></a></li>')
        sections.append(f'<section id="{key}"><h2>{label} ({len(members)})</h2>'
                        + ('<div class="cards">'+''.join(map(card, members))+'</div>' if members else '<p>No matching histories.</p>')
                        + '<p><a href="#summary">Back to summary</a></p></section>')
    median = sum(flags(r)[0] == '1' for r in rows)
    previous = sum(flags(r)[1] == '1' for r in rows)
    provenance = ''.join(f'<dt>{label}</dt><dd>{e(first[field])}</dd>' for label, field in (
        ('Method', 'method_version'), ('Access', 'access'), ('Agent', 'agent'),
        ('Earlier dataset', 'earlier_dataset_id'), ('Later dataset', 'later_dataset_id'),
        ('Earlier retrieval', 'earlier_retrieved_at'), ('Later retrieval', 'later_retrieved_at'),
        ('Earlier candidate SHA-256', 'earlier_candidate_sha256'), ('Later candidate SHA-256', 'later_candidate_sha256'),
        ('Earlier original ZIP SHA-256', 'earlier_original_sha256'), ('Later original ZIP SHA-256', 'later_original_sha256'),
        ('Provenance status', 'provenance_status')))
    status = ('Historical offline comparison — not published' if first['provenance_status'] ==
              'runtime_reported_transport_not_independently_authenticated' else 'Synthetic or unverified comparison — not observations')
    style = '''*{box-sizing:border-box}body{margin:0;background:#f2f5f8;color:#182538;font:16px/1.5 system-ui,sans-serif}main{max-width:1120px;margin:auto;padding:clamp(12px,3vw,32px)}h1{font-size:clamp(26px,4vw,44px);line-height:1.15;margin:.25em 0}h2{font-size:1.35rem}h3{margin:0;overflow-wrap:anywhere}p{margin:.65em 0}a{color:#14539c}a:focus-visible{outline:3px solid #14539c;outline-offset:3px}nav ul,.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:12px}nav ul{padding:0;list-style:none;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr))}.intro p{margin:.35em 0}.intro .window{margin:0;overflow-wrap:anywhere}nav ul{margin:12px 0}nav a,article,.intro{display:block;background:white;border:1px solid #cbd5e1;border-radius:12px;padding:14px}nav a{font-weight:600;min-height:44px}nav strong{display:block;font-size:1.6rem}@media(max-width:600px){header p{margin:0 0 6px}h1{font-size:26px;margin:0 0 12px}.intro{padding:10px}nav a{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:8px 12px;line-height:1.35}nav strong{flex:none;font-size:1.4rem}}.muted{color:#475569;font-size:.88rem;overflow-wrap:anywhere}table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:.88rem}th,td{text-align:right;padding:8px 3px;border-bottom:1px solid #dbe2ea;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}th:first-child{text-align:left;width:48%}dt{font-weight:600}dd{margin:0 0 .75em;overflow-wrap:anywhere}section{margin-top:30px;scroll-margin-top:12px}'''
    document = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Dayflare · Window comparison</title><style>{style}</style></head><body><main>'
                f'<header><p class="muted">{status}</p><h1>Compare two attention snapshots</h1></header>'
                f'<div class="intro" id="summary"><p>30 selected EN/RU Wikipedia title histories · {sum(int(r["overlap_days"]) for r in rows)} identical shared title-days.</p>'
                f'<p class="window"><strong>Earlier:</strong> {window("earlier")} UTC</p>'
                f'<p class="window"><strong>Later:</strong> {window("later")} UTC</p>'
                '<p>Overlapping, non-independent windows; title requests, not unique people or a representative sample.</p></div>'
                '<nav aria-label="Direction change groups"><ul>'+''.join(nav)+'</ul></nav>'
                f'<p><strong>{median}/30</strong> median directions changed · <strong>{previous}/30</strong> previous-week directions changed.</p>'
                f'<p>Earlier final week: {week("earlier")} UTC. Later final week: {week("later")} UTC.</p>'
                '<p class="muted">A direction is the sign of a signed delta; changes include transitions through zero. The two 35-day windows overlap and are not independent samples or stitched histories. Requests are not unique people, lifecycle labels, importance or causes. The selected cohort is not representative.</p>'+''.join(sections)
                +'<section><h2>Source and reproduction</h2><p>Exact shared-day agreement is not independent authentication of transport or proof of historical page identity.</p><dl>'+provenance
                +f'<dt>Comparison CSV SHA-256</dt><dd>{sha256(comparison).hexdigest()}</dd></dl><p><a href="https://github.com/drevendev/Dayflare/blob/master/docs/M1_30_SOURCE_CAPSULE.md#compare-two-overlapping-dated-30-title-source-windows">Reproduce the comparison on GitHub</a></p></section></main></body></html>')
    return document.encode('utf-8')
