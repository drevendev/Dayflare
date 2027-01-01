"""Export daily tables of the pinned, unpublished Dec25 or Dec29 reader; no network."""
import argparse
import csv
from datetime import date, timedelta
from hashlib import sha256
from html import unescape
from io import StringIO
import os
from pathlib import Path
import re
import tempfile

PIN = 'bb0fec9cc9501b956f30bd0209ce2852b0c64068e6f09436ebae180dc4c82507'
DATASET = 'b9ec01d5cfa4f3a470796019f774b0466293277919d025f218544a7ad30e6e5b'
START = date(2026, 11, 21)
END = date(2026, 12, 25)
DEC29_PIN = '517c930f3f548975a50a51262cef37a29a89cd2c87a1087340f324b0a4ca2b0d'
DEC29_DATASET = 'ca55732d89b684b91d6e0a4f07fcdc33e15a907e2522bc246ba4fc4d0dfd960f'
DEC29_START = date(2026, 11, 25)
DEC29_END = date(2026, 12, 29)
IDS = {('en.wikipedia', n) for n in (3921, 4650, 5134, 5363, 5973, 18839, 25202, 155311, 23713433, 23976719)} | {
    ('ru.wikipedia', n) for n in (463, 1200, 4665, 6269, 7638, 7963, 8474, 10646, 30265, 50260)}
CARD = re.compile(r'<div class="card" data-series="(detail-(en|ru)-wikipedia-(\d+))" data-title="([^"<>]+)" data-page-id="(\d+)" data-edition="((?:en|ru)\.wikipedia)" data-subject="(books|culture|games|science|sport)"[^>]*>')
DAY = re.compile(r'<tr id="day-(detail-(?:en|ru)-wikipedia-\d+)-(\d{4}-\d{2}-\d{2})"><th scope="row">([^<]+)</th><td>([\d,]+)</td></tr>')
FIELDS = ('edition', 'selected_page_id', 'title', 'subject', 'utc_date', 'requests',
          'observation_start', 'observation_end', 'dataset_id', 'method_version',
          'access', 'agent', 'source_html_sha256', 'provenance')


def _profile(snapshot):
    if snapshot == '2026-12-25':
        return PIN, DATASET, START, END
    if snapshot == '2026-12-29':
        return DEC29_PIN, DEC29_DATASET, DEC29_START, DEC29_END
    raise ValueError('unsupported snapshot')


def _rows(text, *, snapshot='2026-12-25'):
    pin, dataset, start, end = _profile(snapshot)
    cards, days = {}, {}
    for key, lang, key_id, title, page_id, edition, subject in CARD.findall(text):
        identity = (edition, int(page_id))
        if key in cards or identity not in IDS or lang + '.wikipedia' != edition or key_id != page_id:
            raise ValueError('invalid or duplicate card identity')
        cards[key] = (edition, int(page_id), unescape(title), subject)
        days[key] = []
    if len(cards) != 20 or {v[:2] for v in cards.values()} != IDS:
        raise ValueError('unexpected cohort')
    for key, stamp, label, count in DAY.findall(text):
        if key not in days or len(days[key]) >= 35:
            raise ValueError('unexpected daily identity or length')
        expected = (start + timedelta(days=len(days[key]))).isoformat()
        if stamp != expected or label != expected:
            raise ValueError('missing, duplicate or unordered UTC day')
        value = int(count.replace(',', ''))
        if count != f'{value:,}':
            raise ValueError('invalid request count')
        days[key].append((stamp, value))
    if any(len(v) != 35 for v in days.values()):
        raise ValueError('incomplete daily table')
    for key in sorted(cards):
        for stamp, value in days[key]:
            yield (*cards[key], stamp, value, start.isoformat(), end.isoformat(),
                   dataset, 'v0-empirical-35d', 'all-access', 'user', pin,
                   'pinned_unpublished_reader_only_not_upstream_verified')


def _selection(series, start, end, *, snapshot='2026-12-25'):
    _, _, observed_start, observed_end = _profile(snapshot)
    start, end = start or observed_start, end or observed_end
    if not observed_start <= start <= end <= observed_end:
        raise ValueError('UTC selection must be within the complete observation window')
    if series is None:
        return IDS, start, end
    chosen = set(series)
    if not chosen or len(chosen) != len(series) or not chosen <= IDS:
        raise ValueError('unknown, empty or duplicate series selection')
    return chosen, start, end


def _series(value):
    match = re.fullmatch(r'(en|ru)\.wikipedia:([1-9][0-9]*)', value)
    if not match:
        raise argparse.ArgumentTypeError('expected edition:page_id, e.g. en.wikipedia:5134')
    return match[1] + '.wikipedia', int(match[2])


def _utc_date(value):
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return parsed
    except ValueError:
        pass
    raise argparse.ArgumentTypeError('expected YYYY-MM-DD UTC date')


def render(raw, *, series=None, start=None, end=None, snapshot='2026-12-25'):
    pin, _, _, _ = _profile(snapshot)
    if sha256(raw).hexdigest() != pin:
        raise ValueError(f'{snapshot} reader SHA-256 mismatch')
    out = StringIO(newline='')
    writer = csv.writer(out, lineterminator='\r\n')
    writer.writerow(FIELDS)
    chosen, first, last = _selection(series, start, end, snapshot=snapshot)
    rows = list(_rows(raw.decode('utf-8'), snapshot=snapshot))
    writer.writerows(row for row in rows if row[:2] in chosen
                     and first.isoformat() <= row[4] <= last.isoformat())
    return out.getvalue().encode('utf-8')


def export(source, destination, *, series=None, start=None, end=None, snapshot='2026-12-25'):
    source, destination = Path(source), Path(destination)
    data = render(source.read_bytes(), series=series, start=start, end=end, snapshot=snapshot)
    tmp = tempfile.NamedTemporaryFile(dir=destination.parent, delete=False)
    path = Path(tmp.name)
    try:
        with tmp:
            tmp.write(data)
            tmp.flush()
        os.link(path, destination)
    finally:
        path.unlink()
    return sha256(data).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reader', type=Path)
    parser.add_argument('csv', type=Path)
    parser.add_argument('--snapshot', choices=('2026-12-25', '2026-12-29'),
                        default='2026-12-25', help='exact pinned reader edition (default: 2026-12-25)')
    parser.add_argument('--series', action='append', type=_series,
                        help='repeat edition:page_id to select specific histories')
    parser.add_argument('--start', type=_utc_date, help='inclusive UTC start')
    parser.add_argument('--end', type=_utc_date, help='inclusive UTC end')
    args = parser.parse_args(argv)
    try:
        chosen, first, last = _selection(args.series, args.start, args.end, snapshot=args.snapshot)
        digest = export(args.reader, args.csv, series=args.series,
                        start=args.start, end=args.end, snapshot=args.snapshot)
    except (ValueError, OSError) as exc:
        parser.exit(2, f'READER_CSV_REJECTED: {exc}\n')
    print(f'{len(chosen) * ((last - first).days + 1)} reader-only daily rows; SHA-256 {digest}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
