"""Matched-weekday omission on a pinned historical reader; no network."""
import argparse
import csv
from io import StringIO
from datetime import date, timedelta
from fractions import Fraction
from hashlib import sha256
from html import escape, unescape
import json
from pathlib import Path
import re
import sys

PIN = '179dca0d55b4cdb58cdbd5d3c1f8a01b74f3763889bbad34a3c6f5da0a8e3c63'
ROUTE = 'https://drevendev.github.io/Dayflare/dayflare-10-2026-11-28.html'
START = date(2026, 10, 25)
IDS = {'detail-en-wikipedia-' + str(i) for i in (6644, 23579, 48193, 333987, 7239234)} | {
    'detail-ru-wikipedia-' + str(i) for i in (7817, 36225, 83471, 149670, 1016844)}
VERSION = 'matched-weekday-omission-v1'
SIGNAL_PIN = '6d93986a15cfed35e3f4e22d0a2903a869e2b4f3d06734d6c884bac16c873ce1'
SIGNAL_ROUTE = 'https://drevendev.github.io/Dayflare/dayflare-10-2026-12-01-signal.html'
SIGNAL_START = date(2026, 10, 28)
SIGNAL_IDS = {'detail-en-wikipedia-' + str(i) for i in (4444, 7021, 316480, 506291, 758512)} | {
    'detail-ru-wikipedia-' + str(i) for i in (125662, 267579, 1809884, 2019476, 2214990)}
DEC03_PIN = '9fd5941e1f2d87fb45be55ecfb0a66038e1db3ba721a721a7c6047747392285c'
DEC03_ROUTE = 'https://drevendev.github.io/Dayflare/dayflare-10-2026-12-03.html'
DEC03_START = date(2026, 10, 30)
# The Dec 3 snapshot uses the same ten local title-history keys as Nov 28.
# Retained accepted visitor artifact, not a published Pages route.
DEC06_PIN = '940555867a024d0fdbf80fc462c4e378f09bbef36e18b39a6bb9d3d072c5ad0b'
DEC06_SOURCE = 'https://github.com/drevendev/Dayflare/actions/runs/48374156717/artifacts/16319675472'
DEC06_START = date(2026, 11, 2)
DEC06_IDS = {'detail-en-wikipedia-' + str(i) for i in (15132961, 16824, 506305, 703971, 949096)} | {
    'detail-ru-wikipedia-' + str(i) for i in (126535, 1360495, 1979770, 3733588, 71037)}
# Git-retained, browser-accepted November 23 summary reader.
NICHE19_PIN = '8045f27d478ee096adac09db35d35f767b45699aaf009483a206d4d617ef1d64'
NICHE19_ROUTE = 'https://drevendev.github.io/Dayflare/dayflare-19-2026-11-23-summary.html'
NICHE19_START = date(2026, 10, 20)
NICHE19_IDS = {'detail-en-wikipedia-' + str(i) for i in
               (10011, 21489, 34526, 52642, 63136, 72839, 262723, 488005, 703297, 17880813)} | {
    'detail-ru-wikipedia-' + str(i) for i in
    (24522, 72002, 128613, 143474, 280643, 787715, 1822889, 1919610, 5601656)}
# Browser-accepted historical Dec 8 reader; no hosted route is asserted.
DEC08_PIN = '48199f08b370542e3c65c19d2342691a776f78e7dd7921fbebc3ab7117b61fb0'
DEC08_SOURCE = 'https://github.com/drevendev/Dayflare/actions/runs/49028005731/artifacts/16639507968'
DEC08_START = date(2026, 11, 4)
DEC08_IDS = {'detail-en-wikipedia-' + str(i) for i in
    (155311, 18839, 23604, 23713433, 23976719, 25202, 26787, 27815578,
     29773, 3921, 4650, 5134, 5363, 5973, 7955)} | {
    'detail-ru-wikipedia-' + str(i) for i in
    (10646, 10889, 1200, 1921, 2292804, 24226, 2561, 30265, 463, 4665,
     50260, 6269, 7638, 7963, 8474)}
# Immutable Dec 14 reader, accepted public visitor evidence in #521.
DEC14_PIN = '297688ba0c1efc01b08eb1e42ed139a1ca38604eee1671e87a1fb1a11d682b35'
DEC14_ROUTE = ('https://drevendev.github.io/Dayflare/m1/archives/'
               '906fc915646ad66eff2c05e46ef01ef2ee29e95d40d72a4d90dc7d5e0c23ce81/index.html')
DEC14_START = date(2026, 11, 10)
DEC14_IDS = {'detail-en-wikipedia-' + str(i) for i in
    (3921, 4650, 5134, 5363, 5973, 18839, 25202, 155311, 23713433, 23976719)} | {
    'detail-ru-wikipedia-' + str(i) for i in
    (463, 1200, 4665, 6269, 7638, 7963, 8474, 10646, 30265, 50260)}
# Accepted staged Dec 25 reader, not a published route.
DEC25_PIN = 'bb0fec9cc9501b956f30bd0209ce2852b0c64068e6f09436ebae180dc4c82507'
DEC25_SOURCE = 'https://github.com/drevendev/Dayflare/actions/runs/52357296076/artifacts/18074669196'
DEC25_MEMBER = 'm1-pages-stage/m1/archives/b9ec01d5cfa4f3a470796019f774b0466293277919d025f218544a7ad30e6e5b/index.html'
DEC25_START = date(2026, 11, 21)
DEC25_IDS = DEC14_IDS.copy()
# Accepted staged Dec 29 reader, not a published route.
DEC29_PIN = '517c930f3f548975a50a51262cef37a29a89cd2c87a1087340f324b0a4ca2b0d'
DEC29_SOURCE = 'https://github.com/drevendev/Dayflare/actions/runs/53087586361/artifacts/18380972011'
DEC29_MEMBER = 'm1-pages-stage/m1/archives/ca55732d89b684b91d6e0a4f07fcdc33e15a907e2522bc246ba4fc4d0dfd960f/index.html'
DEC29_START = date(2026, 11, 25)
DEC29_IDS = DEC14_IDS.copy()
WEEKDAYS = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')


def sign(x):
    return (x > 0) - (x < 0)


def deltas(weeks):
    prior = sorted(weeks[:4])
    return Fraction(weeks[4]) - Fraction(prior[1] + prior[2], 2), weeks[4] - weeks[3]


def diagnose(daily, start=START):
    if len(daily) != 35 or any(type(n) is not int or n < 0 for n in daily):
        raise ValueError('expected 35 complete nonnegative integer days')
    weeks = [sum(daily[i:i+7]) for i in range(0, 35, 7)]
    original = deltas(weeks)
    omissions = [deltas([w - daily[7*i+j] for i, w in enumerate(weeks)]) for j in range(7)]
    result = {}
    for i, label in enumerate(('median', 'adjacent')):
        values = [pair[i] for pair in omissions]
        result[label] = {'original': str(original[i]), 'min': str(min(values)), 'max': str(max(values)),
                         'direction_sensitive': any(sign(v) != sign(original[i]) for v in values)}
    result['omissions'] = [{'weekday': WEEKDAYS[(start.weekday() + j) % 7],
                            'median': str(a), 'adjacent': str(b)} for j, (a, b) in enumerate(omissions)]
    return result


def extract(raw, panel='nov28'):
    if panel == 'nov28':
        pin, route, start, ids = PIN, ROUTE, START, IDS
    elif panel == 'dec1-signal':
        pin, route, start, ids = SIGNAL_PIN, SIGNAL_ROUTE, SIGNAL_START, SIGNAL_IDS
    elif panel == 'dec03':
        pin, route, start, ids = DEC03_PIN, DEC03_ROUTE, DEC03_START, IDS
    elif panel == 'dec06-low-volume':
        pin, route, start, ids = DEC06_PIN, DEC06_SOURCE, DEC06_START, DEC06_IDS
    elif panel == 'nov23-niche':
        pin, route, start, ids = NICHE19_PIN, NICHE19_ROUTE, NICHE19_START, NICHE19_IDS
    elif panel == 'dec08':
        pin, route, start, ids = DEC08_PIN, DEC08_SOURCE, DEC08_START, DEC08_IDS
    elif panel == 'dec14':
        pin, route, start, ids = DEC14_PIN, DEC14_ROUTE, DEC14_START, DEC14_IDS
    elif panel == 'dec25':
        pin, route, start, ids = DEC25_PIN, DEC25_SOURCE, DEC25_START, DEC25_IDS
    elif panel == 'dec29':
        pin, route, start, ids = DEC29_PIN, DEC29_SOURCE, DEC29_START, DEC29_IDS
    else:
        raise ValueError('unknown historical panel')
    if sha256(raw).hexdigest() != pin:
        raise ValueError('accepted HTML SHA-256 mismatch')
    html = raw.decode('utf-8')
    rows = {}
    pattern = r'<tr id="day-(detail-(?:en|ru)-wikipedia-\d+)-(\d{4}-\d{2}-\d{2})"><th scope="row">([^<]+)</th><td>([\d,]+)</td></tr>'
    for key, stamp, label, count in re.findall(pattern, html):
        entries = rows.setdefault(key, [])
        expected = (start + timedelta(days=len(entries))).isoformat()
        if stamp != expected or label != stamp:
            raise ValueError('unexpected daily date or order')
        entries.append(int(count.replace(',', '')))
    if set(rows) != ids or any(len(v) != 35 for v in rows.values()):
        raise ValueError('unexpected cohort or incomplete daily table')
    result = []
    for key, daily in sorted(rows.items()):
        titles = re.findall(r'<h3 id="heading-' + key + r'"(?: lang="ru")?>([^<]+)</h3>', html)
        if len(titles) != 1:
            raise ValueError('missing or ambiguous title heading')
        row = {'id': key, 'title': unescape(titles[0]), **diagnose(daily, start)}
        if panel in ('dec1-signal', 'dec03', 'dec06-low-volume', 'nov23-niche', 'dec08', 'dec14', 'dec25', 'dec29'):
            weeks = [sum(daily[i:i+7]) for i in range(0, 35, 7)]
            row['latest_views'] = weeks[-1]
            row['prior_median_exact'] = str(weeks[-1] - deltas(weeks)[0])
        result.append(row)
    return {'version': VERSION, 'source_html_sha256': pin, 'source': route,
            'observation_start': start.isoformat(),
            'observation_end': (start + timedelta(days=34)).isoformat(), 'rows': result}


def render_sensitive_index(rows):
    links = []
    for row in rows:
        labels = [label for key, label in (('median', 'Four-week median'), ('adjacent', 'Prior week'))
                  if row[key]['direction_sensitive']]
        if labels:
            edition = row['id'].split('-')[1]
            links.append(f'<li><a href="#weekday-{row["id"]}"><span lang="{edition}">{escape(row["title"])}</span>'
                         f' · {edition.upper()}</a> — {" and ".join(labels)}</li>')
    listing = '<ul>' + ''.join(links) + '</ul>' if links else '<p>No direction-sensitive histories in this test.</p>'
    return ('<nav aria-label="Direction-sensitive histories"><h2 id="weekday-index" tabindex="-1">'
            f'{len(links)} of {len(rows)} histories change direction</h2>' + listing +
            '<p>All histories and their exact six-day deltas follow below.</p></nav>')


def render(report):
    def fmt(x):
        value = Fraction(x)
        if value.denominator == 1:
            return str(value)
        return ('-' if value < 0 else '') + str(abs(value.numerator) // 2) + '.5'
    artifact_only = report['source'] in (DEC06_SOURCE, DEC08_SOURCE, DEC25_SOURCE, DEC29_SOURCE)
    member = 'historical/index.html' if report['source'] == DEC08_SOURCE else 'edition/index.html'
    if report['source'] == DEC25_SOURCE:
        member = DEC25_MEMBER
    elif report['source'] == DEC29_SOURCE:
        member = DEC29_MEMBER
    archive_note = (f'<p><a href="{report["source"]}">Retained source archive</a> (GitHub sign-in may be required). '
                    f'Extract {member} to inspect the exact daily tables. This edition is not asserted to be published.</p>'
                    if artifact_only else '')
    indexed = report['source'] in (DEC08_SOURCE, DEC14_ROUTE, DEC25_SOURCE, DEC29_SOURCE)
    cards = []
    for row in sorted(report['rows'], key=lambda r: not (r['median']['direction_sensitive'] or r['adjacent']['direction_sensitive'])):
        fields = []
        for key, title in [('median', 'Versus four-week median'), ('adjacent', 'Versus prior week')]:
            v = row[key]
            fields.append(f'<dt>{title}</dt><dd>{fmt(v["original"])} (7 days); {fmt(v["min"])} to {fmt(v["max"])} (6 days). '
                          + ('Direction changes.' if v['direction_sensitive'] else 'Direction unchanged in this test.') + '</dd>')
        details = ''.join(f'<tr><th scope="row">{escape(x["weekday"])}</th><td>{fmt(x["median"])}</td><td>{fmt(x["adjacent"])}</td></tr>' for x in row['omissions'])
        edition = row["id"].split("-")[1]
        title_text = escape(row["title"])
        volume = ''
        if 'latest_views' in row:
            volume = (f'<p>Latest complete week: {row["latest_views"]:,} requests; '
                      f'prior four-week median: {fmt(row["prior_median_exact"])} requests.</p>')
        history_link = ('' if artifact_only else
                        f'<p><a href="{report["source"]}#{row["id"]}">Inspect exact seven-day history</a></p>')
        heading_attributes = f' id="weekday-{row["id"]}" tabindex="-1"' if indexed else ''
        return_link = '<p><a href="#weekday-index">Back to direction-sensitive histories</a></p>' if indexed else ''
        cards.append(f'<section><h2{heading_attributes}><span lang="{edition}">{title_text}</span> · {edition.upper()}</h2>{volume}<dl>{"".join(fields)}</dl>'
                     f'<table><caption>Six-day deltas by omitted UTC weekday</caption><thead><tr><th scope="col">Omit</th><th scope="col">Median</th><th scope="col">Prior</th></tr></thead><tbody>{details}</tbody></table>'
                     f'{history_link}{return_link}</section>')
    m, a = (sum(r[k]['direction_sensitive'] for r in report['rows']) for k in ('median', 'adjacent'))
    start, end = (date.fromisoformat(report[k]) for k in ('observation_start', 'observation_end'))
    months = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December')
    window = f'{start.day} {months[start.month-1]}–{end.day} {months[end.month-1]} {end.year}'
    count = len(report['rows'])
    count_label = 'ten' if count == 10 else str(count)
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Dayflare · Weekday sensitivity</title><style>body{font:1rem/1.5 system-ui;background:#f4f7fa;color:#17283b;margin:0}main{max-width:60rem;margin:auto;padding:1rem}section{background:white;border:1px solid #bbcbd9;border-radius:.75rem;padding:1rem;margin:1rem 0}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:.3rem;border-bottom:1px solid #bbcbd9}dd{margin:0 0 .75rem}a{color:#164c85}a:focus-visible{outline:3px solid #164c85;outline-offset:3px}code{overflow-wrap:anywhere}</style><main>'
            f'<h1>Does one weekday change the direction?</h1><p>{window} UTC · {count_label} selected EN/RU title histories · dated historical diagnostic.</p>'
            f'<p><strong>{m}/{count} median directions; {a}/{count} adjacent-week directions change.</strong></p>'
            '<p>Remove the same weekday from all five weeks. Compare six-day totals only with other six-day totals. The seven-day atlas metrics remain canonical. Zero is a distinct direction. These are pageview requests, not people; the test is not a confidence interval, seasonal control, causal explanation or lifecycle label.</p>'
            + archive_note + (render_sensitive_index(report['rows']) if indexed else '') + ''.join(cards) + f'<p>Source HTML SHA-256: <code>{report["source_html_sha256"]}</code></p><p><a href="https://github.com/drevendev/Dayflare">Source and feedback on GitHub</a></p></main></html>\n')


def render_csv(report):
    """Export exact signed deltas; seven-day values never mix with six-day totals."""
    output = StringIO(newline='')
    writer = csv.writer(output, lineterminator='\n')
    writer.writerow(('method', 'source', 'source_html_sha256', 'observation_start',
                     'observation_end', 'title_history_id', 'edition', 'title',
                     'omitted_utc_weekday', 'days_per_week', 'median_delta_numerator',
                     'median_delta_denominator', 'prior_week_delta_requests',
                     'median_direction_changed', 'prior_week_direction_changed'))
    prefix = tuple(report[k] for k in ('version', 'source', 'source_html_sha256',
                                       'observation_start', 'observation_end'))
    for row in sorted(report['rows'], key=lambda r: r['id']):
        base_median = Fraction(row['median']['original'])
        base_prior = Fraction(row['adjacent']['original'])
        scenarios = [('none', 7, base_median, base_prior)]
        scenarios.extend((o['weekday'], 6, Fraction(o['median']), Fraction(o['adjacent']))
                         for o in row['omissions'])
        for omitted, days, median, prior in scenarios:
            if prior.denominator != 1:
                raise ValueError('prior-week delta must be integral')
            writer.writerow((*prefix, row['id'], row['id'].split('-')[1], row['title'],
                             omitted, days, median.numerator, median.denominator,
                             prior.numerator, int(sign(median) != sign(base_median)),
                             int(sign(prior) != sign(base_prior))))
    return output.getvalue()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reader', type=Path)
    formats = parser.add_mutually_exclusive_group()
    formats.add_argument('--html', action='store_true')
    formats.add_argument('--csv', action='store_true', help='exact seven-day and six-day deltas as UTF-8 CSV')
    parser.add_argument('--panel', choices=('nov28', 'dec1-signal', 'dec03', 'dec06-low-volume', 'nov23-niche', 'dec08', 'dec14', 'dec25', 'dec29'), default='nov28')
    parser.add_argument('--output', type=Path,
                        help='Write complete UTF-8 bytes to a new file without replacement')
    args = parser.parse_args(argv)
    try:
        result = extract(args.reader.read_bytes(), args.panel)
        # Preserve the existing UTF-8 HTML/CSV bytes and ASCII JSON serialization.
        output = (render_csv(result) if args.csv else render(result) + '\n'
                  if args.html else json.dumps(result, ensure_ascii=True, indent=2) + '\n')
        if args.output is not None:
            from .m1_30_signal_csv import _write_new_csv
            _write_new_csv(args.output, output.encode('utf-8'))
        elif args.csv or args.html:
            if hasattr(sys.stdout, 'buffer'):
                sys.stdout.buffer.write(output.encode('utf-8'))
            else:
                sys.stdout.write(output)
        else:
            # Keep JSON's legacy text-stream behavior.
            sys.stdout.write(output)
    except (OSError, ValueError) as exc:
        parser.exit(2, f'WEEKDAY_DIAGNOSTIC_REJECTED: {exc}\n')


if __name__ == '__main__':
    main()
