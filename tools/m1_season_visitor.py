"""Offline visitor edition of the pinned D02 historical-window acquisition."""
import argparse
from datetime import date, timedelta
from fractions import Fraction
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import quote
from zipfile import ZipFile

ZIP_PIN = '4d5af594ebb2ae1591bd3eecf6f3fafd95bf704a4d7574fbb1c4da4c4fe99cc4'
ATLAS_PIN = '6d93986a15cfed35e3f4e22d0a2903a869e2b4f3d06734d6c884bac16c873ce1'
REPORT_PIN = '49993c94de4f458860e35c2cddd7fdc88f07661e7407d488845d9ea05c11e98a'
PAGES = [('en.wikipedia', 4444, 'Bandy'), ('ru.wikipedia', 125662, 'Хоккей с мячом'),
         ('en.wikipedia', 316480, 'Angband (video game)'), ('ru.wikipedia', 2214990, 'Angband')]
START = date(2026, 10, 28)
OFFSETS = (104, 52, 0)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return sha256(raw).hexdigest()


def replay(archive):
    """Verify the original bytes and independently reconcile all 420 counts."""
    archive = Path(archive)
    require(archive.stat().st_size == 43067 and digest(archive.read_bytes()) == ZIP_PIN, 'archive pin mismatch')
    with ZipFile(archive) as z:
        expected = {f'{p}-{i}-{o}weeks.json' for p, i, _ in PAGES for o in OFFSETS[:-1]}
        names = expected | {'atlas.html', 'report.html', 'report.json', 'receipt.json'}
        require(len(z.namelist()) == len(names) and set(z.namelist()) == names and z.testzip() is None, 'archive members')
        receipt = json.loads(z.read('receipt.json'))
        raw = z.read('atlas.html')
        report_bytes = z.read('report.json')
        require(digest(raw) == receipt['source_html_sha256'] == ATLAS_PIN, 'atlas pin')
        require(digest(report_bytes) == REPORT_PIN, 'report pin')
        require(set(receipt['outputs']) == {'report.json', 'report.html'}, 'output inventory')
        for name, pin in receipt['outputs'].items():
            require(digest(z.read(name)) == pin, 'output digest')
        report = json.loads(report_bytes)
        require(report['source_html_sha256'] == ATLAS_PIN and report['method'] == 'matched-historical-title-windows-v1', 'method or atlas')
        require([(r['project'], r['observed_current_page_id'], r['title']) for r in report['rows']] == PAGES, 'cohort')
        require(receipt['historical_days'] == 280 and receipt['retained_current_days'] == 140, 'coverage')
        sources = {s['file']: s for s in receipt['sources']}
        require(len(receipt['sources']) == 8 and set(sources) == expected, 'source inventory')
        atlas = raw.decode('utf-8')
        for row, (project, pid, title) in zip(report['rows'], PAGES):
            require([w['offset_weeks'] for w in row['windows']] == list(OFFSETS), 'window order')
            for w in row['windows']:
                offset = w['offset_weeks']
                start = START - timedelta(weeks=offset)
                end = start + timedelta(days=34)
                dates = [start + timedelta(days=i) for i in range(35)]
                require((w['start'], w['end']) == (start.isoformat(), end.isoformat()), 'window dates')
                if offset:
                    name = f'{project}-{pid}-{offset}weeks.json'
                    s, body = sources[name], z.read(name)
                    article = title.replace(' ', '_')
                    endpoint = ('https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/'
                                f'{project}.org/all-access/user/{quote(article, safe="")}/daily/{start:%Y%m%d}/{end:%Y%m%d}')
                    require((s['project'], s['observed_current_page_id'], s['title'], s['offset_weeks'], s['start'], s['end'], s['endpoint']) ==
                            (project, pid, title, offset, w['start'], w['end'], endpoint), 'receipt identity')
                    require(s['http_status'] == 200 and len(body) == s['body_bytes'] and digest(body) == s['body_sha256'], 'source digest or status')
                    items = json.loads(body)['items']
                    require(len(items) == 35, 'incomplete source')
                    counts = []
                    for d, item in zip(dates, items):
                        require((item['project'], item['article'], item['access'], item['agent'], item['granularity'], item['timestamp']) ==
                                (project, article, 'all-access', 'user', 'daily', f'{d:%Y%m%d}00'), 'source row scope')
                        counts.append(item['views'])
                else:
                    key = f'detail-{project.replace(".", "-")}-{pid}'
                    pairs = re.findall(rf'<tr id="day-{key}-(\d{{4}}-\d{{2}}-\d{{2}})"><th scope="row">[^<]+</th><td>([\d,]+)</td></tr>', atlas)
                    require([d for d, _ in pairs] == [d.isoformat() for d in dates], 'atlas dates')
                    counts = [int(n.replace(',', '')) for _, n in pairs]
                require(len(counts) == 35 and all(type(n) is int and 0 <= n < 2**53 for n in counts), 'invalid count')
                weeks = [sum(counts[i:i+7]) for i in range(0, 35, 7)]
                a, b = sorted(weeks[:4])[1:3]
                median = Fraction(a+b, 2)
                delta = weeks[-1] - median
                lift = str(delta/median) if median else None
                require((w['weekly'], w['latest'], w['prior_median_exact'], w['median_delta_exact'], w['adjacent_delta'], w['relative_lift_exact']) ==
                        (weeks, weeks[-1], str(median), str(delta), weeks[-1]-weeks[-2], lift), 'summary mismatch')
        return report


def percent(value):
    if value is None:
        return 'Unavailable (zero baseline)'
    # Exact rational rounding to hundredths of one percentage point.
    hundredths = round(Fraction(value) * 10000)
    sign = '+' if hundredths > 0 else '−' if hundredths < 0 else ''
    if hundredths == 0 and Fraction(value):
        return 'Between 0 and +0.01%' if Fraction(value) > 0 else 'Between −0.01% and 0'
    return f'{sign}{abs(hundredths)//100}.{abs(hundredths)%100:02d}%'


def exact_count(value, signed=False):
    n = Fraction(value)
    require(n.denominator in (1, 2), 'unexpected median precision')
    sign = '−' if n < 0 else '+' if signed and n > 0 else ''
    return sign + f'{abs(n.numerator)//n.denominator:,}' + ('.5' if n.denominator == 2 else '')


def render(report):
    sections = []
    for row in report['rows']:
        edition = row['project'].split('.')[0]
        cards = []
        for w in row['windows']:
            latest = w['latest']
            lift = w['relative_lift_exact']
            weeks = ''.join(f'<li><span>W{i+1}</span><strong>{n:,}</strong></li>' for i, n in enumerate(w['weekly']))
            exact = f'<small>Exact ratio: {escape(lift)}</small>' if lift is not None else ''
            cards.append(f'<article><h3>{escape(w["start"])} – {escape(w["end"])}</h3>'
                         f'<p class="lead">{latest:,} <span>latest-week requests</span></p>'
                         f'<ol aria-label="Five consecutive weekly counts" class="weeks">{weeks}</ol>'
                         '<dl><div><dt>Prior median</dt>' f'<dd>{exact_count(w["prior_median_exact"])}</dd></div>'
                         '<div><dt>Median change</dt>' f'<dd>{exact_count(w["median_delta_exact"], True)}</dd></div>'
                         '<div><dt>Prior-week change</dt>' f'<dd>{exact_count(w["adjacent_delta"], True)}</dd></div>'
                         f'<div><dt>Relative to median</dt><dd>{percent(lift)}{exact}</dd></div></dl></article>')
        link = report['source'] + f'#detail-{edition}-wikipedia-{row["observed_current_page_id"]}'
        sections.append(f'<section><h2><span lang="{edition}">{escape(row["title"])}</span> · {edition.upper()}</h2>'
                        '<div class="cards">' + ''.join(cards) + '</div>'
                        f'<p><a href="{escape(link, quote=True)}">Inspect 2026 atlas history</a></p></section>')
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Dayflare · Historical title windows</title><style>'
            '*{box-sizing:border-box}body{margin:0;background:#f4f7fa;color:#17283b;font:1rem/1.5 system-ui}'
            'main{max-width:76rem;margin:auto;padding:clamp(.65rem,2vw,2rem)}h1{font-size:clamp(1.7rem,4vw,2.7rem);line-height:1.15}'
            'h2{font-size:1.3rem}h3{font-size:1rem;margin:0}section{margin:2rem 0}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,19rem),1fr));gap:.75rem}'
            'article{min-width:0;background:white;border:1px solid #bbcbd9;border-radius:.75rem;padding:.75rem;overflow-wrap:anywhere}'
            '.lead{font-size:1.75rem;font-weight:700;margin:.5rem 0}.lead span{font-size:.875rem;font-weight:400;display:block}'
            '.weeks{list-style:none;padding:0;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:.15rem;font-size:.8rem;font-variant-numeric:tabular-nums}'
            '.weeks li{background:#edf3fa;padding:.3rem .1rem;text-align:center;border-radius:.3rem}.weeks li:last-child{background:#d6e5f4}.weeks span,.weeks strong,small{display:block}'
            'dl{margin:0}dl div{padding:.35rem 0;border-top:1px solid #d5e0e9}dt{font-size:.85rem}dd{margin:0;font-weight:650;font-variant-numeric:tabular-nums}small{font-weight:400}'
            'a{color:#164c85}:focus-visible{outline:3px solid #164c85;outline-offset:3px}a{display:inline-block;padding:.35rem 0}</style></head>'
            '<body><main><h1>Does a change recur near the same time of year?</h1>'
            '<p>Four selected EN/RU article-title histories · 420 daily counts · three 35-day UTC windows, aligned by weekdays (52/104-week shifts).</p>'
            '<p>Historical data retrieved 5 Dec 2026 UTC; current window ends 1 Dec 2026. Historical page identity is unknown. '
            'Requests are not people; three selected windows do not establish seasonality, causes or lifecycle classes. Angband is a contrast example, not a validated negative control.</p>'
            '<p>W1–W5 are consecutive seven-day totals within each window. Relative change is (W5 − median of W1–W4) / median, rounded to two percentage decimals; zero median is unavailable.</p>'
            + ''.join(sections) + '<footer><p>Source: Wikimedia Analytics (all-access, user, daily; CC0 data). '
            '<a href="https://github.com/drevendev/Dayflare/actions/runs/47488159160/artifacts/15918933083">Original acquisition evidence (GitHub sign-in may be required)</a>. '
            '<a href="https://github.com/drevendev/Dayflare">Source and feedback on GitHub</a>.</p></footer></main></body></html>\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    html = render(replay(args.archive)).encode('utf-8')
    with args.output.open('xb') as f:
        f.write(html)
    print(digest(html))


if __name__ == '__main__':
    main()
