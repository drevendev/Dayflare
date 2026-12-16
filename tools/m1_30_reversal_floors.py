"""Explore reversal floors on the pinned Nov 21 / Dec 8 comparison (not new data)."""
import argparse
import csv
from fractions import Fraction
from hashlib import sha256
from io import StringIO
from pathlib import Path

PIN = '4f6399a4760aa4a1b621fa3445390f5ed03c61b49e45c9fa4764fc4bc471e1ce'
METHOD = 'strict-reversal-floors-v1'
METRICS = ('median', 'previous_week')
FLOORS = [(a, 0) for a in (0, 10, 50, 100, 250, 500)] + [(0, p) for p in (1, 5, 10, 20)] + [(50, 5), (100, 5)]
PREFIX = ('method', 'comparison_sha256', 'earlier_end', 'later_end', 'overlap_days', 'absolute_floor', 'relative_percent_floor')


def sign(n):
    return (n > 0) - (n < 0)


def classify(a, b, base_a, base_b, absolute, percent):
    if min(base_a, base_b, absolute, percent) < 0:
        raise ValueError('negative basis or floor')
    if sign(a) == sign(b):
        return 'same'
    if not a or not b:
        return 'zero_transition'
    if min(abs(a), abs(b)) < absolute:
        return 'below_absolute'
    if percent:
        if min(base_a, base_b) == 0:
            return 'undefined_relative'
        if 100 * min(abs(a) / Fraction(base_a), abs(b) / Fraction(base_b)) < percent:
            return 'below_relative'
    return 'opposite'


def load(raw):
    if sha256(raw).hexdigest() != PIN:
        raise ValueError('comparison SHA-256 mismatch; regenerate the exact #496 CSV')
    rows = list(csv.DictReader(StringIO(raw.decode('utf-8'), newline='')))
    if len(rows) != 30 or len({r['project_page_id'] for r in rows}) != 30:
        raise ValueError('expected 30 unique local identities')
    result = []
    for r in rows:
        if (r['earlier_end'], r['later_end'], r['overlap_days'], r['method_version'], r['access'], r['agent']) != ('2026-11-21', '2026-12-08', '18', 'v0-empirical-35d', 'all-access', 'user'):
            raise ValueError('incompatible window or method')
        edition = r['project_page_id'].split(':')[0]
        if edition not in ('en.wikipedia', 'ru.wikipedia'):
            raise ValueError('unexpected edition')
        counts = [Fraction(r[f'{s}_last_week']) for s in ('earlier', 'later')]
        if any(v < 0 or v.denominator != 1 for v in counts):
            raise ValueError('invalid weekly count')
        metrics = {}
        for m in METRICS:
            a, b = [Fraction(r[f'{s}_{m}_delta']) for s in ('earlier', 'later')]
            bases = (counts[0] - a, counts[1] - b)
            if any(v < 0 or v.denominator not in ((1, 2) if m == 'median' else (1,)) for v in bases):
                raise ValueError('invalid metric basis')
            if int(r[m + '_sign_changed']) != int(sign(a) != sign(b)):
                raise ValueError('inconsistent sign flag')
            metrics[m] = (a, b, *bases)
        result.append((r['project_page_id'], edition, r['title'], metrics))
    return sorted(result)


def render(rows, *, detail=False):
    out = StringIO(newline='')
    w = csv.writer(out, lineterminator='\r\n')
    if detail:
        w.writerow((*PREFIX, 'project_page_id', 'edition', 'title', 'metric', 'earlier_delta', 'later_delta', 'earlier_basis', 'later_basis', 'status'))
    else:
        w.writerow((*PREFIX, 'edition', 'histories', 'median_opposite', 'previous_week_opposite', 'both_opposite', 'median_zero_transitions', 'previous_week_zero_transitions', 'median_undefined_relative', 'previous_week_undefined_relative'))
    for absolute, percent in FLOORS:
        prefix = (METHOD, PIN, '2026-11-21', '2026-12-08', 18, absolute, percent)
        statuses = []
        for identity, edition, title, metrics in sorted(rows):
            status = {m: classify(*metrics[m], absolute, percent) for m in METRICS}
            statuses.append((edition, status))
            if detail:
                for m in METRICS:
                    w.writerow((*prefix, identity, edition, title, m, *metrics[m], status[m]))
        if not detail:
            for edition in ('all', 'en.wikipedia', 'ru.wikipedia'):
                group = [s for e, s in statuses if edition == 'all' or edition == e]
                def count(m, status):
                    return sum(s[m] == status for s in group)
                w.writerow((*prefix, edition, len(group), count('median', 'opposite'), count('previous_week', 'opposite'), sum(all(s[m] == 'opposite' for m in METRICS) for s in group), count('median', 'zero_transition'), count('previous_week', 'zero_transition'), count('median', 'undefined_relative'), count('previous_week', 'undefined_relative')))
    return out.getvalue().encode('utf-8')


def main(argv=None):
    from .m1_30_signal_csv import _write_new_csv
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('comparison', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--details', action='store_true', help='one row per title, metric and exploratory floor')
    args = parser.parse_args(argv)
    _write_new_csv(args.destination, render(load(args.comparison.read_bytes()), detail=args.details))


if __name__ == '__main__':
    main()
