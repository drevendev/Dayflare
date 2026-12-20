"""Summarize joint sign reversals in the pinned #500 CSV; not new observations.

Usage: python -m tools.m1_30_joint_weekday weekday-reversals.csv joint.json
"""
import argparse
import csv
import json
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from io import StringIO
from pathlib import Path

PIN = 'cc8e89f898de942e09678c762c9ea415b0dba211de7de455e842ef9a00bb9b0f'
DAYS = ('none', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')
METRICS = ('median', 'previous_week')
FIELDS = ('project_page_id', 'title', 'subject', 'metric', 'omitted_utc_weekday', 'earlier_delta', 'later_delta', 'status')


def summarize(rows, *, absolute_floor=0):
    if type(absolute_floor) is not int or absolute_floor < 0:
        raise ValueError('absolute floor must be a nonnegative integer')
    groups = {}
    for r in rows:
        key = r['project_page_id']
        edition, sep, page = key.partition(':')
        if edition not in ('en.wikipedia', 'ru.wikipedia') or not sep or not page.isascii() or not page.isdigit() or page.startswith('0'):
            raise ValueError('invalid local identity')
        meta = (r['title'], r['subject'])
        previous, cells = groups.setdefault(key, (meta, {}))
        metric, day = cell = (r['metric'], r['omitted_utc_weekday'])
        if previous != meta or cell in cells or metric not in METRICS or day not in DAYS:
            raise ValueError('invalid or duplicate scenario')
        a, b = Fraction(r['earlier_delta']), Fraction(r['later_delta'])
        if any(v.denominator not in ((1, 2) if metric == 'median' else (1,)) for v in (a, b)):
            raise ValueError('invalid signed precision')
        opposite = a*b < 0
        status = 'opposite' if opposite else ('zero_transition' if (a == 0) != (b == 0) else 'same')
        if r['status'] != status:
            raise ValueError('status disagrees with exact deltas')
        cells[cell] = opposite and min(abs(a), abs(b)) >= absolute_floor
    if Counter(k.partition(':')[0] for k in groups) != {'en.wikipedia': 15, 'ru.wikipedia': 15}:
        raise ValueError('expected 15 EN and 15 RU identities')
    entries = []
    counts = dict.fromkeys(DAYS, 0)
    for key, (meta, cells) in sorted(groups.items()):
        if len(cells) != len(METRICS)*len(DAYS):
            raise ValueError('incomplete scenario grid')
        joint = [day for day in DAYS if all(cells[m, day] for m in METRICS)]
        for day in joint:
            counts[day] += 1
        category = ('stable' if len(joint) == len(DAYS) else 'full_sensitive' if 'none' in joint else 'omission_only' if joint else 'none')
        entries.append(dict(project_page_id=key, title=meta[0], subject=meta[1], category=category, joint_scenarios=joint))
    categories = Counter(e['category'] for e in entries)
    result = dict(method='joint-matched-weekday-reversal-v1', source_csv_sha256=PIN, earlier_end='2026-11-21', later_end='2026-12-08', overlap_days=18, histories=len(entries), scenario_counts=counts, category_counts={k: categories[k] for k in ('stable', 'full_sensitive', 'omission_only', 'none')}, entries=entries, limits='Selected overlapping title-scoped request histories; not confidence, lifecycle labels, causation or new observations.')
    if absolute_floor:
        result.update(method='joint-matched-weekday-absolute-floor-v1',
                      absolute_floor_requests=absolute_floor,
                      floor_scope='Both signed deltas for each of the two metrics must reach the floor in the same scenario. Six-day and seven-day totals are not normalized.',
                      limits=result['limits'] + ' Exploratory absolute floor, not a recommended threshold.')
    return result


def render(raw, *, absolute_floor=0):
    if sha256(raw).hexdigest() != PIN:
        raise ValueError('weekday CSV SHA-256 mismatch; regenerate the exact #500 output')
    reader = csv.DictReader(StringIO(raw.decode('utf-8'), newline=''))
    if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames) or not set(FIELDS).issubset(reader.fieldnames):
        raise ValueError('invalid CSV header')
    return (json.dumps(summarize(reader, absolute_floor=absolute_floor), ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def render_csv(raw, *, absolute_floor=0):
    """Export one filterable row per identity, using the same pinned analysis."""
    result = json.loads(render(raw, absolute_floor=absolute_floor))
    out = StringIO(newline='')
    writer = csv.writer(out, lineterminator='\r\n')
    writer.writerow(('method', 'source_csv_sha256', 'earlier_end', 'later_end',
                     'overlap_days', 'absolute_floor_requests', 'project_page_id',
                     'title', 'subject', 'category', 'full', *DAYS[1:],
                     'qualifying_scenario_count', 'limits'))

    def safe(value):
        return "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) or value.startswith(('\t', '\r', '\n')) else value

    for entry in result['entries']:
        scenarios = entry['joint_scenarios']
        writer.writerow((result['method'], result['source_csv_sha256'],
                         result['earlier_end'], result['later_end'], result['overlap_days'],
                         absolute_floor, entry['project_page_id'], safe(entry['title']),
                         safe(entry['subject']), entry['category'],
                         *(int(day in scenarios) for day in DAYS), len(scenarios), result['limits']))
    return out.getvalue().encode('utf-8')


def render_floor_sweep(raw, *, floors):
    """Export one aggregate row per exploratory absolute floor."""
    if not isinstance(floors, (list, tuple)) or not 1 <= len(floors) <= 16:
        raise ValueError('provide 1–16 distinct nonnegative integer floors')
    if any(type(floor) is not int or floor < 0 for floor in floors) or len(set(floors)) != len(floors):
        raise ValueError('provide 1–16 distinct nonnegative integer floors')
    out = StringIO(newline='')
    writer = csv.writer(out, lineterminator='\r\n')
    categories = ('stable', 'full_sensitive', 'omission_only', 'none')
    writer.writerow(('method', 'source_csv_sha256', 'earlier_end', 'later_end',
                     'overlap_days', 'histories', 'absolute_floor_requests', *categories,
                     'full', *DAYS[1:], 'limits'))
    for floor in sorted(floors):
        result = json.loads(render(raw, absolute_floor=floor))
        writer.writerow((result['method'], result['source_csv_sha256'],
                         result['earlier_end'], result['later_end'], result['overlap_days'],
                         result['histories'], floor,
                         *(result['category_counts'][category] for category in categories),
                         *(result['scenario_counts'][day] for day in DAYS),
                         'Exploratory comparison; no recommended threshold. Six-day and seven-day totals are not normalized. ' + result['limits']))
    return out.getvalue().encode('utf-8')


def main(argv=None):
    from .m1_30_signal_csv import _write_new_csv
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--absolute-floor', type=int, default=None,
                        help='exploratory minimum absolute request delta in both windows and both metrics (default: 0)')
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--csv', action='store_true', help='export per-title scenario flags instead of JSON')
    output.add_argument('--floor-sweep', type=int, nargs='+', metavar='FLOOR',
                        help='export aggregate CSV for 1–16 distinct exploratory absolute floors')
    args = parser.parse_args(argv)
    if args.absolute_floor is not None and args.absolute_floor < 0:
        parser.error('--absolute-floor must be nonnegative')
    if args.floor_sweep is not None:
        if args.absolute_floor is not None:
            parser.error('--floor-sweep cannot be combined with --absolute-floor')
        payload = render_floor_sweep(args.source.read_bytes(), floors=args.floor_sweep)
    else:
        renderer = render_csv if args.csv else render
        payload = renderer(args.source.read_bytes(), absolute_floor=args.absolute_floor or 0)
    _write_new_csv(args.destination, payload)


if __name__ == '__main__':
    main()
