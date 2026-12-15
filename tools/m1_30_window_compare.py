"""Compare two pinned overlapping 30-title source ZIPs, offline and without stitching."""
from __future__ import annotations

import argparse
import csv
from datetime import date, timedelta
from io import StringIO
from pathlib import Path

from .m1_30_signal_csv import _load_verified_members, _write_new_csv, half, signals


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _index(candidate, receipt):
    start = date.fromisoformat(receipt['observation_start'])
    end = date.fromisoformat(receipt['observation_end'])
    require(end - start == timedelta(days=34), 'expected 35 complete days')
    dates = [(start + timedelta(days=i)).isoformat() for i in range(35)]
    indexed = {}
    for row, source in zip(candidate['series'], receipt['sources'], strict=True):
        key = (row['project'], row['page_id'])
        require(key == (source['project'], source['page_id']) and key not in indexed,
                'duplicate or mismatched identity')
        require([point['date'] for point in row['daily']] == dates,
                'incomplete or unordered daily window')
        counts = [point['views'] for point in row['daily']]
        require(all(type(v) is int and v >= 0 for v in counts), 'invalid daily count')
        indexed[key] = ((row['title'], source['subject'], row['access'], row['agent']),
                        dict(zip(dates, counts, strict=True)))
    require(len(indexed) == 30, 'expected 30 unique histories')
    return dates, indexed


def _text(value):
    return "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) or value.startswith(('\t', '\r', '\n')) else value


def _metrics(values):
    counts = list(values.values())
    weeks = [sum(counts[i:i+7]) for i in range(0, 35, 7)]
    _, delta, _, step, _ = signals(weeks)
    return weeks[-1], delta, step


def render_comparison(earlier, later, earlier_pin, later_pin):
    """Render only after each candidate and receipt has passed source verification."""
    a, ar = earlier
    b, br = later
    require((a['method_version'], a['provider_lag_days']) ==
            (b['method_version'], b['provider_lag_days']), 'incompatible method or lag')
    require(ar['provenance_status'] == br['provenance_status'], 'incompatible provenance')
    ad, ai = _index(a, ar)
    bd, bi = _index(b, br)
    require(ad[-1] < bd[-1], 'earlier window must precede later window')
    common = sorted(set(ad) & set(bd))
    require(bool(common), 'windows do not overlap')
    require(ai.keys() == bi.keys(), 'different local identity cohort')
    out = StringIO(newline='')
    writer = csv.writer(out, lineterminator='\r\n')
    writer.writerow(('project_page_id', 'title', 'subject', 'access', 'agent',
                     'earlier_start', 'earlier_end', 'later_start', 'later_end',
                     'overlap_start', 'overlap_end', 'overlap_days', 'overlap_requests',
                     'earlier_last_week', 'later_last_week', 'earlier_median_delta',
                     'later_median_delta', 'earlier_previous_week_delta', 'later_previous_week_delta',
                     'median_sign_changed', 'previous_week_sign_changed', 'method_version',
                     'earlier_dataset_id', 'later_dataset_id', 'earlier_retrieved_at', 'later_retrieved_at',
                     'earlier_candidate_sha256', 'later_candidate_sha256',
                     'earlier_original_sha256', 'later_original_sha256', 'provenance_status'))
    def sign(value):
        return (value > 0) - (value < 0)
    for project, page_id in sorted(ai):
        meta, av = ai[(project, page_id)]
        other, bv = bi[(project, page_id)]
        require(meta == other, f'title, subject or filters changed: {project}:{page_id}')
        require(all(av[d] == bv[d] for d in common), f'overlap mismatch: {project}:{page_id}')
        al, am, astep = _metrics(av)
        bl, bm, bstep = _metrics(bv)
        writer.writerow((f'{project}:{page_id}', *map(_text, meta), ad[0], ad[-1], bd[0], bd[-1],
                         common[0], common[-1], len(common), sum(av[d] for d in common), al, bl,
                         half(am), half(bm), astep, bstep, int(sign(am) != sign(bm)),
                         int(sign(astep) != sign(bstep)), _text(a['method_version']),
                         _text(a['dataset_id']), _text(b['dataset_id']), ar['retrieved_at'], br['retrieved_at'],
                         ar['candidate_sha256'], br['candidate_sha256'], earlier_pin, later_pin,
                         ar['provenance_status']))
    return out.getvalue().encode('utf-8')


def export(earlier, later, destination, earlier_pin, later_pin, *, html=False):
    from .m1_30_source_capsule import extract_source_members
    a = _load_verified_members(extract_source_members(earlier, earlier_pin))
    b = _load_verified_members(extract_source_members(later, later_pin))
    result = render_comparison(a, b, earlier_pin, later_pin)
    if html:
        from .m1_30_window_reader import render_html
        result = render_html(result)
    _write_new_csv(destination, result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('earlier', type=Path)
    parser.add_argument('later', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--earlier-sha256', required=True)
    parser.add_argument('--later-sha256', required=True)
    parser.add_argument('--html', action='store_true', help='render a standalone comparison reader instead of CSV')
    args = parser.parse_args(argv)
    export(args.earlier, args.later, args.destination, args.earlier_sha256, args.later_sha256, html=args.html)


if __name__ == '__main__':
    main()
