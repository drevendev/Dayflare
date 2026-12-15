"""Export exact weekly signals or daily observations from a pinned 30-title source, offline."""
from __future__ import annotations

import argparse
import csv
from fractions import Fraction
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from urllib.parse import unquote_to_bytes


def signals(weekly):
    if len(weekly) != 5 or any(type(v) is not int or v < 0 for v in weekly):
        raise ValueError('five nonnegative integer weekly totals required')
    ordered = sorted(weekly[:4])
    baseline = Fraction(ordered[1] + ordered[2], 2)
    delta = weekly[-1] - baseline
    step = weekly[-1] - weekly[-2]
    relative = None if baseline == 0 else delta / baseline
    sign = lambda x: (x > 0) - (x < 0)
    return baseline, delta, relative, step, sign(delta) * sign(step) == -1


def half(value):
    return str(value.numerator) if value.denominator == 1 else (
        ('-' if value < 0 else '') + str(abs(value.numerator) // 2) + '.5')


def _require_real_receipt(receipt):
    if receipt['provenance_status'] != 'runtime_reported_transport_not_independently_authenticated':
        raise ValueError('real-source receipt required; synthetic input rejected')


def render_csv(candidate, receipt):
    """Only call with a source-verified candidate and receipt."""
    _require_real_receipt(receipt)
    out = StringIO(newline='')
    writer = csv.writer(out, lineterminator='\r\n')
    writer.writerow(('project_page_id', 'title', 'subject', 'week1', 'week2', 'week3', 'week4', 'week5',
                     'prior4_median', 'median_delta', 'relative_lift_numerator', 'relative_lift_denominator',
                     'adjacent_week_step', 'opposite_nonzero_signs', 'dataset_id', 'method_version',
                     'observation_start', 'observation_end', 'retrieved_at', 'access', 'agent',
                     'candidate_sha256', 'source_endpoint', 'body_sha256', 'provenance_status'))
    for row, source in zip(candidate['series'], receipt['sources'], strict=True):
        counts = [d['views'] for d in row['daily']]
        weekly = [sum(counts[i:i+7]) for i in range(0, 35, 7)]
        baseline, delta, rel, step, opposite = signals(weekly)
        title = row['title']
        if title.lstrip().startswith(('=', '+', '-', '@')) or title.startswith(('\t', '\r', '\n')):
            title = "'" + title
        writer.writerow((f"{row['project']}:{row['page_id']}", title, source['subject'], *weekly,
                         half(baseline), half(delta), '' if rel is None else rel.numerator,
                         '' if rel is None else rel.denominator, step, int(opposite), candidate['dataset_id'],
                         candidate['method_version'], receipt['observation_start'], receipt['observation_end'],
                         receipt['retrieved_at'], row['access'], row['agent'], receipt['candidate_sha256'],
                         source['endpoint'], source['body_sha256'], receipt['provenance_status']))
    return out.getvalue().encode('utf-8')


def render_daily_csv(candidate, receipt):
    """Same exact five-column bytes as the reader's no-JS cohort download."""
    _require_real_receipt(receipt)
    from .m1_30_reader import cohort_daily_csv

    payload = cohort_daily_csv(candidate['series'], candidate['dataset_id'],
                               candidate['method_version'])
    prefix = 'data:text/csv;charset=utf-8,'
    if not payload.startswith(prefix):
        raise ValueError('unexpected daily cohort CSV representation')
    return unquote_to_bytes(payload[len(prefix):])


def _write_new_csv(destination: Path, result: bytes) -> None:
    """Expose only complete bytes, atomically, without replacing an existing path."""
    temp = None
    try:
        with NamedTemporaryFile(dir=destination.parent, prefix='.dayflare-weekly-',
                                delete=False) as stream:
            temp = Path(stream.name)
            if stream.write(result) != len(result):
                raise OSError('incomplete CSV write')
            stream.flush()
            os.fsync(stream.fileno())
        # Same-directory hard link is atomic and refuses an existing destination.
        # Unsupported filesystems fail closed; never fall back to an overwrite.
        os.link(temp, destination)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def _load_verified_members(members):
    from .rolling_pageview_source import verify_bundle
    from .rolling_window_gate import stamp
    candidate = json.loads(members['candidate.json'])
    receipt = json.loads(members['source-receipt.json'])
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / 'raw').mkdir()
        for name, raw in members.items():
            (root / name).write_bytes(raw)
        proof = verify_bundle(root, now=stamp(receipt['retrieved_at']))
        if proof['series'] != 30 or proof['observations'] != 1050:
            raise ValueError('expected 30 complete histories')
    _require_real_receipt(receipt)
    return candidate, receipt


def _export_members(members, destination, *, daily=False):
    candidate, receipt = _load_verified_members(members)
    result = (render_daily_csv if daily else render_csv)(candidate, receipt)
    _write_new_csv(destination, result)
    return result


def export(capsule, destination, capsule_pin, original_pin, *, daily=False):
    from .m1_30_source_capsule import unpack

    return _export_members(unpack(capsule, capsule_pin, original_pin), destination, daily=daily)


def export_original(source, destination, original_pin, *, daily=False):
    """Export only source-verified rows; no capsule, HTML or network needed."""
    from .m1_30_source_capsule import extract_source_members

    return _export_members(extract_source_members(source, original_pin), destination, daily=daily)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--capsule-sha256', help='verify the retained text capsule')
    mode.add_argument('--original-zip', action='store_true', help='read pinned ZIP directly')
    parser.add_argument('--original-sha256', required=True)
    parser.add_argument('--daily', action='store_true',
                        help='export all 1050 exact daily observations instead of weekly signals')
    args = parser.parse_args(argv)
    if args.original_zip:
        export_original(args.source, args.destination, args.original_sha256, daily=args.daily)
    else:
        export(args.source, args.destination, args.capsule_sha256, args.original_sha256,
               daily=args.daily)


if __name__ == '__main__':
    main()
