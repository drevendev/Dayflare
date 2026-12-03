"""Offline edition-share diagnostic for the immutable Nov 29 atlas."""
import argparse
from datetime import date, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re

PIN = '825d716ac7711b61c067fc53a9beeeab659fc10d6d0d3e03dd938d4c792a2a9e'
ROUTE = 'https://drevendev.github.io/Dayflare/dayflare-10-2026-11-29.html'
START = date(2026, 10, 26)
DAYS = [(START + timedelta(days=i)).isoformat() for i in range(35)]
PAIR = {'en': ('333987', 'The Master and Margarita'), 'ru': ('36225', 'Мастер и Маргарита')}
VERSION = 'edition-share-weekly-v1'


def endpoint(edition):
    return ('https://wikimedia.org/api/rest_v1/metrics/pageviews/aggregate/'
            f'{edition}.wikipedia/all-access/user/daily/2026102600/2026112900')


def extract(raw):
    if sha256(raw).hexdigest() != PIN:
        raise ValueError('accepted Nov 29 reader SHA-256 mismatch')
    html = raw.decode('utf-8')
    result = {}
    for edition, (page_id, _) in PAIR.items():
        key = f'detail-{edition}-wikipedia-{page_id}'
        pattern = (r'<tr id="day-' + key + r'-(\d{4}-\d{2}-\d{2})">'
                   r'<th scope="row">([^<]+)</th><td>([\d,]+)</td></tr>')
        rows = re.findall(pattern, html)
        if [stamp for stamp, _, _ in rows] != DAYS or any(a != b for a, b, _ in rows):
            raise ValueError('missing, duplicate or reordered title dates')
        result[edition] = [int(n.replace(',', '')) for _, _, n in rows]
    return result


def _unique_members(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON object key')
        result[key] = value
    return result


def aggregate(raw, edition):
    if len(raw) > 1024 * 1024:
        raise ValueError('aggregate input exceeds 1 MiB')
    doc = json.loads(raw, object_pairs_hook=_unique_members)
    if not isinstance(doc, dict) or not isinstance(doc.get('items'), list):
        raise ValueError('aggregate items missing')
    rows = doc['items']
    if len(rows) != 35:
        raise ValueError('aggregate must contain 35 complete days')
    counts = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('invalid aggregate row')
        expected = {'project': edition + '.wikipedia', 'access': 'all-access',
                    'agent': 'user', 'granularity': 'daily'}
        if any(row.get(k) != v for k, v in expected.items()):
            raise ValueError('aggregate edition/filter mismatch')
        stamp = row.get('timestamp')
        views = row.get('views')
        if not isinstance(stamp, str) or type(views) is not int or views <= 0:
            raise ValueError('invalid timestamp or nonpositive edition total')
        if stamp in counts:
            raise ValueError('duplicate aggregate date')
        counts[stamp] = views
    stamps = [d.replace('-', '') + '00' for d in DAYS]
    if set(counts) != set(stamps):
        raise ValueError('aggregate window mismatch')
    return [counts[s] for s in stamps]


def compare(title_counts, inputs):
    if set(title_counts) != set(PAIR) or set(inputs) - set(PAIR):
        raise ValueError('unexpected edition')
    result = {'version': VERSION, 'source': ROUTE, 'source_html_sha256': PIN,
              'basis_scope': 'supplied aggregate JSON; origin not independently authenticated',
              'observation_start': DAYS[0], 'observation_end': DAYS[-1], 'editions': {}}
    for edition, (page_id, title) in PAIR.items():
        daily = title_counts[edition]
        if len(daily) != 35 or any(type(n) is not int or n < 0 for n in daily):
            raise ValueError('invalid title history')
        raw = inputs.get(edition)
        totals = aggregate(raw, edition) if raw is not None else None
        if totals is not None and any(n > d for n, d in zip(daily, totals)):
            raise ValueError('title count exceeds edition total')
        weeks = []
        for i in range(0, 35, 7):
            views = sum(daily[i:i+7])
            basis = sum(totals[i:i+7]) if totals is not None else None
            share = Fraction(views * 1_000_000, basis) if basis is not None else None
            weeks.append({'start': DAYS[i], 'end': DAYS[i+6], 'title_views': views,
                          'edition_views': basis, 'per_million_exact': str(share) if share is not None else None})
        result['editions'][edition] = {
            'project': edition + '.wikipedia', 'page_id': int(page_id), 'title': title,
            'aggregate_endpoint': endpoint(edition),
            'aggregate_sha256': sha256(raw).hexdigest() if raw is not None else None,
            'basis_status': 'supplied_unverified_origin' if raw is not None else 'unavailable',
            'weeks': weeks}
    return result


def display_share(value):
    if value is None:
        return 'Unavailable'
    f = Fraction(value)
    with localcontext() as ctx:
        ctx.prec = 40
        return f'{Decimal(f.numerator) / Decimal(f.denominator):.4f}'


def metric_cell(label, value):
    return (f'<td role="cell"><span class="mobile-label" aria-hidden="true">{label}</span>'
            f'<span class="metric-value">{value}</span></td>')


def latest_summary(report):
    rows = []
    for edition, data in report['editions'].items():
        week = data['weeks'][-1]
        rows.append(f'<span class="latest-edition"><strong>{edition.upper()}</strong>: '
                    f'{week["title_views"]:,} title views · '
                    f'{display_share(week["per_million_exact"])} per million</span>')
    return ('<p class="latest-summary"><strong>Latest complete week · 23–29 November UTC</strong>'
            + ''.join(rows) + '</p>')


def render(report):
    sections = []
    for edition, row in report['editions'].items():
        key = f'detail-{edition}-wikipedia-{row["page_id"]}'
        body = ''.join(
            f'<tr role="row"><th scope="row" role="rowheader">{w["start"]} to {w["end"]}</th>'
            + metric_cell('Title views', f'{w["title_views"]:,}')
            + metric_cell('Edition views', format(w["edition_views"], ",") if w["edition_views"] is not None else "Unavailable")
            + metric_cell('Per million', display_share(w["per_million_exact"])) + '</tr>' for w in row['weeks'])
        sections.append(f'<section><h2><span lang="{edition}">{escape(row["title"])}</span> · {edition.upper()}</h2>'
                        '<table role="table"><caption>Five complete UTC weeks</caption><thead role="rowgroup"><tr role="row">'
                        '<th scope="col" role="columnheader">Week</th><th scope="col" role="columnheader">Title views</th>'
                        '<th scope="col" role="columnheader">Edition views</th><th scope="col" role="columnheader">Per million</th>'
                        '</tr></thead><tbody role="rowgroup">' + body + '</tbody></table>'
                        f'<p><a href="{ROUTE}#{key}">Exact title history</a> · '
                        f'<a href="{endpoint(edition)}">Aggregate source endpoint</a></p>'
                        f'<p>Aggregate input SHA-256: <code>{row["aggregate_sha256"] or "Unavailable"}</code></p></section>')
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Dayflare · Edition share</title><style>body{font:1rem/1.5 system-ui;color:#17283b;background:#f4f7fa;margin:0}'
            'main{max-width:60rem;margin:auto;padding:.75rem}section{background:white;border:1px solid #bbcbd9;border-radius:.75rem;padding:.65rem;margin:1rem 0}'
            'table{width:100%;border-collapse:collapse;font-size:.85rem;table-layout:fixed;font-variant-numeric:tabular-nums}'
            'th,td{text-align:left;overflow-wrap:anywhere;padding:.35rem .15rem;border-bottom:1px solid #bbcbd9}'
            '.metric-value{display:inline-block;white-space:nowrap;overflow-wrap:normal;max-width:100%}'
            '.mobile-label{display:none}.latest-summary{padding:.75rem;background:white;border-left:4px solid #164c85}'
            '.latest-edition{display:block;margin-top:.25rem}'
            '@media(max-width:600px){table,caption,tbody{display:block}'
            'thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}'
            'tbody tr{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.15rem .5rem;'
            'border-bottom:1px solid #bbcbd9;padding:.35rem 0}'
            'tbody th,tbody td:last-child{grid-column:1/-1}'
            'tbody th,tbody td{display:block;border:0;overflow-wrap:normal;padding:.2rem .1rem}'
            '.mobile-label{display:block;font-size:.75rem;font-weight:600;color:#40566c}}'
            'a{color:#164c85}a:focus-visible{outline:3px solid #164c85;outline-offset:3px}code{overflow-wrap:anywhere}</style><main>'
            '<h1>Compare Wikipedia attention by edition</h1><p>26 October–29 November 2026 UTC · one selected title pair · historical diagnostic.</p>'
            + latest_summary(report) +
            '<p>Per million = sum of title views divided by sum of edition-wide views × 1,000,000. '
            'Both use all-access, user, daily counts. Supplied aggregate inputs are not independently authenticated. '
            'Missing basis is unavailable, not zero. These are title-scoped requests, not unique readers, countries, reading language, causes or lifecycle labels.</p>'
            + ''.join(sections) + f'<p>Source HTML SHA-256: <code>{PIN}</code></p>'
            '<p><a href="https://github.com/drevendev/Dayflare">Source and feedback on GitHub</a></p></main></html>\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reader', type=Path)
    parser.add_argument('--en-aggregate', type=Path)
    parser.add_argument('--ru-aggregate', type=Path)
    parser.add_argument('--html', action='store_true')
    args = parser.parse_args()
    try:
        inputs = {}
        for edition, path in (('en', args.en_aggregate), ('ru', args.ru_aggregate)):
            if path is not None:
                with path.open('rb') as stream:
                    inputs[edition] = stream.read(1024 * 1024 + 1)
        result = compare(extract(args.reader.read_bytes()), inputs)
    except (OSError, ValueError, TypeError) as exc:
        parser.exit(2, f'EDITION_SHARE_REJECTED: {exc}\n')
    print(render(result) if args.html else json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
