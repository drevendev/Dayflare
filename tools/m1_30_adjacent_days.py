"""Explain a 30-title weekly step using seven matched UTC daily differences."""
from __future__ import annotations

import argparse
import csv
from datetime import date, timedelta
from io import StringIO
from pathlib import Path


HEADER = ('project_page_id', 'title', 'subject', 'previous_date_utc',
          'latest_date_utc', 'previous_requests', 'latest_requests',
          'daily_step', 'weekly_step', 'dataset_id', 'method_version',
          'retrieved_at', 'access', 'agent', 'candidate_sha256', 'body_sha256',
          'provenance_status')


def _text(value):
    return "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) or value.startswith(('\t', '\r', '\n')) else value


def render(candidate, receipt):
    """Render only source-verified candidates; no inferred causes or median attribution."""
    if receipt['provenance_status'] != 'runtime_reported_transport_not_independently_authenticated':
        raise ValueError('real-source receipt required')
    start = date.fromisoformat(receipt['observation_start'])
    days = [(start + timedelta(days=i)).isoformat() for i in range(35)]
    if receipt['observation_end'] != days[-1]:
        raise ValueError('expected complete 35-day UTC window')
    if len(candidate['series']) != 30 or len(receipt['sources']) != 30:
        raise ValueError('expected 30 complete histories')
    out = StringIO(newline='')
    writer = csv.writer(out, lineterminator='\r\n')
    writer.writerow(HEADER)
    seen = set()
    for row, source in zip(candidate['series'], receipt['sources'], strict=True):
        key = (row['project'], row['page_id'])
        if key in seen or key != (source['project'], source['page_id']):
            raise ValueError('duplicate or mismatched identity')
        seen.add(key)
        points = row['daily']
        if [p['date'] for p in points] != days or any(p['value_state'] != 'observed' or type(p['views']) is not int or p['views'] < 0 for p in points):
            raise ValueError('invalid daily observations')
        counts = [p['views'] for p in points]
        step = sum(counts[28:35]) - sum(counts[21:28])
        for i in range(7):
            previous, latest = counts[21+i], counts[28+i]
            writer.writerow((f'{key[0]}:{key[1]}', _text(row['title']), _text(source['subject']),
                             days[21+i], days[28+i], previous, latest, latest-previous,
                             step, _text(candidate['dataset_id']), _text(candidate['method_version']),
                             receipt['retrieved_at'], row['access'], row['agent'],
                             receipt['candidate_sha256'], source['body_sha256'], receipt['provenance_status']))
    return out.getvalue().encode('utf-8')


def export(source, destination, original_pin, *, capsule_pin=None):
    from .m1_30_signal_csv import _load_verified_members, _write_new_csv
    from .m1_30_source_capsule import extract_source_members, unpack

    members = (extract_source_members(source, original_pin) if capsule_pin is None
               else unpack(source, capsule_pin, original_pin))
    result = render(*_load_verified_members(members))
    _write_new_csv(destination, result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--original-sha256', required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--original-zip', action='store_true')
    mode.add_argument('--capsule-sha256')
    args = parser.parse_args(argv)
    export(args.source, args.destination, args.original_sha256, capsule_pin=args.capsule_sha256)


if __name__ == '__main__':
    main()
