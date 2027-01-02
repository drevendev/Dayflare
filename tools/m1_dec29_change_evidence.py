"""Combined, unpublished Dec29 change evidence from the exact staged reader."""
import argparse
import base64
import csv
from collections import defaultdict
from datetime import timedelta
from html import escape
from fractions import Fraction
from io import StringIO
from pathlib import Path

from . import m1_dec25_reader_csv as daily
from . import m1_weekday_sensitivity as weekday
from . import m1_one_request_sensitivity as one


def collect(raw):
    data = daily.render(raw, snapshot='2026-12-29')
    groups = defaultdict(list)
    for row in csv.DictReader(StringIO(data.decode('utf-8'), newline='')):
        groups[(row['edition'], int(row['selected_page_id']))].append(row)
    result = []
    for (edition, page), rows in sorted(groups.items()):
        values = [int(row['requests']) for row in rows]
        weeks = [sum(values[i:i+7]) for i in range(0, 35, 7)]
        _, median, _, step = one.measure(weeks)
        omitted = weekday.diagnose(values, daily.DEC29_START)
        changes = [[], []]
        for week, adjustment, totals in one.scenarios(weeks):
            if not week:
                continue
            _, m, _, s = one.measure(totals)
            for i, (new, old) in enumerate(((m, median), (s, step))):
                if weekday.sign(new) != weekday.sign(old):
                    changes[i].append(f'W{week} {adjustment:+d}')
        flags = [label for label, yes in (
            ('Opposite observed directions', weekday.sign(median)*weekday.sign(step) == -1),
            ('Weekday-sensitive median', omitted['median']['direction_sensitive']),
            ('Weekday-sensitive prior week', omitted['adjacent']['direction_sensitive']),
            ('One-request-sensitive median', bool(changes[0])),
            ('One-request-sensitive prior week', bool(changes[1]))) if yes]
        result.append(dict(id=f'detail-{edition[:2]}-wikipedia-{page}',
                           lang=edition[:2], title=rows[0]['title'], weeks=weeks,
                           values=values, median=median, step=step, flags=flags,
                           omitted=omitted, changes=changes))
    return sorted(result, key=lambda row: (not row['flags'], row['id']))


def signed(value):
    return ('+' if value > 0 else '') + str(value)


def overview(rows, label):
    parts = ['<table class="overview"><caption>All selected histories — flagged first</caption><thead><tr><th scope="col">History / flags</th><th scope="col">Latest week</th><th scope="col">Δ median</th><th scope="col">Δ previous</th></tr></thead><tbody>']
    for row in rows:
        count = len(row['flags'])
        flag_text = f'{count} flag' + ('s' if count != 1 else '') if count else 'No flags in tested cases'
        parts.append(f'<tr><th scope="row"><a href="#{row["id"]}-evidence">{label(row)}</a><small>{flag_text}</small></th><td>{row["weeks"][-1]:,}</td><td>{signed(row["median"])}</td><td>{signed(row["step"])}</td></tr>')
    parts.append('</tbody></table>')
    return ''.join(parts)


CSS = """*{box-sizing:border-box}body{margin:0;background:#f4f3ef;color:#202b36;font:16px/1.5 system-ui,sans-serif}
main{max-width:65rem;margin:auto;padding:1rem}header{border-top:5px solid #155a76}
h1{font-size:clamp(2rem,5vw,3.5rem);line-height:1.1}a{color:#155a76}a:focus-visible,summary:focus-visible,h2[tabindex]:focus,h3[tabindex]:focus{outline:3px solid #155a76;outline-offset:3px}
nav a{display:inline-block;padding:.65rem .3rem;min-height:44px}details{background:white;border:1px solid #ccd3d5;border-radius:.75rem;padding:.75rem;margin:.75rem 0}
summary{font-weight:650;cursor:pointer;min-height:44px;padding:.5rem;overflow-wrap:anywhere}
table{width:100%;table-layout:fixed;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:.35rem .2rem;border-bottom:1px solid #ccd3d5;overflow-wrap:anywhere}
caption{text-align:left;font-weight:bold;margin:.6rem 0}.bar{height:.5rem;background:#dce7ea}.bar span{display:block;height:100%;background:#155a76}
.overview th:first-child{width:40%}.overview td{vertical-align:top}.overview th a{display:block;min-height:44px;padding:.4rem 0}.overview small{display:block;font-weight:400}.overview td{font-variant-numeric:tabular-nums}
code{overflow-wrap:anywhere}.flags{color:#79421f;font-weight:600}footer{margin-top:2rem}@media(max-width:400px){table{font-size:.82rem}}"""


def daily_history(values, day):
    parts = ['<details class="daily-history"><summary>All 35 observed daily counts</summary><table><caption>Daily requests across five UTC weeks</caption><thead><tr><th scope="col">UTC date</th><th scope="col">Requests</th></tr></thead><tbody>']
    for i, count in enumerate(values):
        parts.append(f'<tr><th scope="row">{day(i)}</th><td>{count:,}</td></tr>')
    parts.append('</tbody></table></details>')
    return ''.join(parts)


def summary_download(rows):
    payload = base64.b64encode(render_summary_csv(rows)).decode('ascii')
    return ('<p><a id="summary-csv-download" download="dayflare-dec29-summary.csv" '
            f'href="data:text/csv;charset=utf-8;base64,{payload}">Download summary CSV (20 histories)</a> '
            '— same observations and flags, exact median numerator/denominator.</p>')


def render(rows):
    flagged = [row for row in rows if row['flags']]
    def label(row):
        return f'<span lang="{row["lang"]}">{escape(row["title"])}</span> · {row["lang"].upper()}'
    def day(i):
        return (daily.DEC29_START + timedelta(days=i)).isoformat()
    parts = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Dayflare | Change evidence</title><style>', CSS,
             '</style></head><body><main><header><p>Dayflare · unpublished offline diagnostic</p><h1>Which changes deserve a closer look?</h1>',
             '<p>25 November–29 December 2026 UTC · 20 selected EN/RU title histories · 700 daily request counts.</p>',
             '<p>Historical data, not a live feed. Requests are not unique readers, causes or importance. Hypothetical cases are not forecasts or confidence intervals.</p></header>',
             summary_download(rows),
             f'<section aria-labelledby="evidence-index"><h2 id="evidence-index" tabindex="-1">{len(flagged)} of {len(rows)} histories have diagnostic flags</h2><p>Select a history to jump to its evidence. If it stays closed, use the summaries in <a href="#history-list">All histories</a>. Δ values are requests, not percentages.</p>{overview(rows, label)}</section>',
             '<p>Flags mark opposite observed directions or a sign/tie change in a tested scenario. No flag does not establish general robustness. Median and previous-week comparisons are distinct.</p><h2 id="history-list" tabindex="-1">All histories</h2>']
    for row in rows:
        v, w = row['values'], row['weeks']
        opened = ' open' if row['flags'] else ''
        parts.append(f'<details id="{row["id"]}"{opened}><summary>{label(row)} — {w[-1]:,} latest-week requests</summary><h3 id="{row["id"]}-evidence" tabindex="-1">{label(row)} — change evidence</h3>')
        parts.append(f'<p>Vs prior-four-week median: {signed(row["median"])}; vs previous week: {signed(row["step"])}.</p>')
        parts.append('<p class="flags">' + escape('; '.join(row['flags']) or 'No flags in tested cases') + '.</p>')
        for metric, cases in zip(('median', 'adjacent'), row['changes']):
            base = row['omitted'][metric]['original']
            changed = [o['weekday'] for o in row['omitted']['omissions']
                       if weekday.sign(Fraction(o[metric])) != weekday.sign(Fraction(base))]
            parts.append(f'<p>{metric.title()} direction changes: matched weekday omission — {escape(", ".join(changed) or "none")}; hypothetical ±1 request — {escape(", ".join(cases) or "none")}.</p>')
        parts.append('<table><caption>Observed weekly requests (per-history scale)</caption><thead><tr><th scope="col">UTC dates</th><th scope="col">Relative volume</th><th scope="col">Requests</th></tr></thead><tbody>')
        for i, total in enumerate(w):
            parts.append(f'<tr><th scope="row">{day(7*i)} – {day(7*i+6)}</th><td><div class="bar" aria-hidden="true"><span style="width:{100*total/max(1,max(w)):.4f}%"></span></div></td><td>{total:,}</td></tr>')
        parts.append('</tbody></table><table><caption>Matched-day contribution to previous-week change</caption><thead><tr><th scope="col">UTC date pair</th><th scope="col">Previous</th><th scope="col">Latest</th><th scope="col">Difference</th></tr></thead><tbody>')
        for i in range(7):
            parts.append(f'<tr><th scope="row">{day(21+i)} / {day(28+i)}</th><td>{v[21+i]:,}</td><td>{v[28+i]:,}</td><td>{signed(v[28+i]-v[21+i])}</td></tr>')
        parts.append(f'</tbody><tfoot><tr><th scope="row">Sum</th><td>{w[3]:,}</td><td>{w[4]:,}</td><td>{signed(row["step"])}</td></tr></tfoot></table>')
        parts.append(daily_history(v, day))
        parts.append('<p>Matched days decompose the adjacent-week change only, not the median change or its cause.</p><p><a href="#evidence-index">Back to history overview</a></p></details>')
    parts.append(f'<footer><h2>Provenance</h2><p>Method: v0-empirical-35d; matched-weekday-omission-v1; one-request-sensitivity-v1. Source: pinned staged HTML, origin not independently authenticated. <a href="{weekday.DEC29_SOURCE}">Original Actions artifact</a> (sign-in may be required). Member: <code>{weekday.DEC29_MEMBER}</code>. SHA-256 <code>{daily.DEC29_PIN}</code>.</p><p><a href="https://github.com/drevendev/Dayflare">Source and feedback on GitHub</a></p></footer></main></body></html>\n')
    return ''.join(parts)


def render_summary_csv(rows):
    output = StringIO(newline='')
    writer = csv.writer(output, lineterminator='\n')
    writer.writerow(('history_id', 'edition', 'title', 'observation_start_utc',
                     'observation_end_utc', 'week1_requests', 'week2_requests',
                     'week3_requests', 'week4_requests', 'week5_requests',
                     'median_delta_numerator', 'median_delta_denominator',
                     'prior_week_delta_requests', 'diagnostic_flag_count',
                     'diagnostic_flags', 'source_html_sha256', 'source_status'))
    end = (daily.DEC29_START + timedelta(days=34)).isoformat()
    for row in sorted(rows, key=lambda r: (not r['flags'], r['id'])):
        median = Fraction(row['median'])
        writer.writerow((row['id'], row['lang'] + '.wikipedia', row['title'],
                         daily.DEC29_START.isoformat(), end, *row['weeks'],
                         median.numerator, median.denominator, row['step'],
                         len(row['flags']), '; '.join(row['flags']), daily.DEC29_PIN,
                         'staged_unpublished_reader'))
    return output.getvalue().encode('utf-8')


def build(raw, *, summary_csv=False):
    rows = collect(raw)
    return render_summary_csv(rows) if summary_csv else render(rows).encode('utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reader', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--summary-csv', action='store_true',
                        help='Write a source-pinned 20-history summary CSV instead of HTML')
    args = parser.parse_args(argv)
    try:
        from .m1_30_signal_csv import _write_new_csv
        _write_new_csv(args.output, build(args.reader.read_bytes(), summary_csv=args.summary_csv))
    except (ValueError, OSError) as exc:
        parser.exit(2, f'CHANGE_EVIDENCE_REJECTED: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
