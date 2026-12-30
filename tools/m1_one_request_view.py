"""Readable, static companion to the one-request sensitivity CSV."""
from html import escape


def render_html(report, measure, scenarios):
    def sign(n):
        return (n > 0) - (n < 0)

    def signed(n):
        return ("+" if n > 0 else "") + str(n)

    sections = []
    median_count = step_count = variants = 0
    for row in sorted(report['rows'], key=lambda r: r['id']):
        cases = [(w, a, measure(t)) for w, a, t in scenarios(row['weeks'])]
        observed = cases[0][2]
        median_switch = any(sign(m[1]) != sign(observed[1]) for _, _, m in cases[1:])
        step_switch = any(sign(m[3]) != sign(observed[3]) for _, _, m in cases[1:])
        median_count += median_switch
        step_count += step_switch
        variants += len(cases) - 1
        detail = []
        for week, adjustment, m in cases:
            name = f'Week {week}: {adjustment:+d}' if week else 'Observed'
            detail.append(f'<tr><th scope="row">{name}</th><td>{signed(m[1])}</td><td>{signed(m[3])}</td></tr>')
        edition = escape(row['id'].split('-')[1], quote=True)
        label = f'<span lang="{edition}">{escape(row["title"])}</span> ({edition.upper()})'
        status = 'Median direction changes' if median_switch else 'Median direction unchanged'
        status += '; prior-week direction changes' if step_switch else '; prior-week direction unchanged'
        ranges = []
        for metric in (1, 3):
            values = [m[metric] for _, _, m in cases]
            ranges.append(f'{signed(observed[metric])} ({signed(min(values))} to {signed(max(values))})')
        sections.append(f'<details id="{escape(row["id"], quote=True)}"><summary>{label}<span class="metrics">Median {ranges[0]} · Prior week {ranges[1]}</span><span class="status">{status}</span></summary><p>Observed weekly counts: {", ".join(map(str, row["weeks"]))}.</p><table><caption>Exact request differences</caption><thead><tr><th scope="col">Scenario</th><th scope="col">Vs median</th><th scope="col">Vs prior week</th></tr></thead><tbody>{"".join(detail)}</tbody></table></details>')
    count = len(sections)
    start, end = (escape(report[k]) for k in ('observation_start', 'observation_end'))
    source = escape(report['source'])
    digest = escape(report['source_html_sha256'])
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Dayflare | One-request sensitivity</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;max-width:70rem;margin:auto;padding:1rem;color:#203040;background:#f7f9fa}}h1{{line-height:1.15}}details{{background:white;border:1px solid #c5d0d6;border-radius:.5rem;padding:.75rem;margin:.5rem 0}}summary{{cursor:pointer;font-weight:600;min-height:44px;overflow-wrap:anywhere}}summary:focus-visible{{outline:3px solid #1262a3;outline-offset:3px}}table{{width:100%;border-collapse:collapse;table-layout:fixed}}th,td{{padding:.4rem;border-bottom:1px solid #c5d0d6;text-align:left;overflow-wrap:anywhere}}td{{font-variant-numeric:tabular-nums}}code{{overflow-wrap:anywhere}}caption{{text-align:left;font-weight:bold}}.metrics,.status{{display:block;font-weight:400;font-size:.9rem}}.metrics{{font-variant-numeric:tabular-nums}}.status{{color:#405c70}}</style></head><body>
<main><h1>Would one request change the direction?</h1><p>Historical window: {start}–{end} UTC. {count} selected title histories; {variants} hypothetical variants. Median direction changes: {median_count}/{count}. Prior-week direction changes: {step_count}/{count}.</p><p class="source-summary">Local diagnostic — not a public release. Source reader: <code>{source}</code>.</p><p>Each variant adjusts exactly one weekly count by one request. Zero is a separate direction. These are arithmetic stress tests, not new observations, unique readers, forecasts or confidence intervals. Each title shows the observed difference followed by the minimum and maximum across the observed and hypothetical cases, in requests. Median compares the latest week with the median of the four earlier weeks; prior week compares the latest two weeks. Fractions are exact. Open a title to inspect its exact values.</p>{''.join(sections)}<h2>Provenance</h2><p>Method: one-request-sensitivity-v1. Source reader: <code>{source}</code>. SHA-256: <code>{digest}</code>. A source artifact may require sign-in; this local report is not a public release.</p></main></body></html>\n'''
