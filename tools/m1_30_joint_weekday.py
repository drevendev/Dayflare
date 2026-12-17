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


def summarize(rows):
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
        cells[cell] = opposite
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
    return dict(method='joint-matched-weekday-reversal-v1', source_csv_sha256=PIN, earlier_end='2026-11-21', later_end='2026-12-08', overlap_days=18, histories=len(entries), scenario_counts=counts, category_counts={k: categories[k] for k in ('stable', 'full_sensitive', 'omission_only', 'none')}, entries=entries, limits='Selected overlapping title-scoped request histories; not confidence, lifecycle labels, causation or new observations.')


def render(raw):
    if sha256(raw).hexdigest() != PIN:
        raise ValueError('weekday CSV SHA-256 mismatch; regenerate the exact #500 output')
    reader = csv.DictReader(StringIO(raw.decode('utf-8'), newline=''))
    if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames) or not set(FIELDS).issubset(reader.fieldnames):
        raise ValueError('invalid CSV header')
    return (json.dumps(summarize(reader), ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def main(argv=None):
    from .m1_30_signal_csv import _write_new_csv
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args(argv)
    _write_new_csv(args.destination, render(args.source.read_bytes()))


if __name__ == '__main__':
    main()
