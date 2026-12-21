"""Matched UTC-weekday sensitivity of strict reversals, for two pinned 30-title windows."""
import argparse
import csv
from datetime import date, timedelta
from fractions import Fraction
from hashlib import sha256
from io import StringIO
from pathlib import Path

EARLIER = '1721869d687dd5f1b08b9ba9dcd963f8477299151f7f1c5f24090222c14fc305'
EARLIER_CAPSULE = '10d7fa4ed4b7c2bdab98d3c7d4c64a70d12b27aa15df5d4fd67f16194b93c543'
LATER = 'c2987debc6b81e61b4cbddb37c7d670b9e2e38eaf183e51d5d05e316f80d64e3'
LATER_CAPSULE = 'd073af418e7f6674926c6dad82dee23aecd82fa49739c6095d5ebd74fbe5f22e'
COMPARISON = '4f6399a4760aa4a1b621fa3445390f5ed03c61b49e45c9fa4764fc4bc471e1ce'
COMPARISON_HTML = '08e18e748487ac8d9d5776a1ed43d0a18fdd4d9e5434488b5f37d7e438eb6d0b'
METHOD = 'matched-utc-weekday-reversal-v1'
DAYS = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')


def deltas(counts, omit=None):
    dates = sorted(date.fromisoformat(d) for d in counts)
    if len(dates) != 35 or any(b-a != timedelta(days=1) for a,b in zip(dates, dates[1:])):
        raise ValueError('35 consecutive UTC days required')
    if omit is not None and (type(omit) is not int or not 0 <= omit < 7):
        raise ValueError('invalid weekday')
    if any(type(n) is not int or n < 0 for n in counts.values()):
        raise ValueError('nonnegative integer daily counts required')
    weeks = [sum(counts[d.isoformat()] for d in dates[i:i+7] if d.weekday() != omit)
             for i in range(0, 35, 7)]
    base = sorted(weeks[:4])
    return (weeks[-1]-Fraction(base[1]+base[2], 2), Fraction(weeks[-1]-weeks[-2]))


def status(a, b):
    if a*b < 0:
        return 'opposite'
    if (a == 0) != (b == 0):
        return 'zero_transition'
    return 'same'


def render(earlier, later):
    """Inputs are validated indices from the existing two-original comparison."""
    if len(earlier) != 30 or earlier.keys() != later.keys():
        raise ValueError('expected matching 30 identities')
    out = StringIO(newline='')
    writer = csv.writer(out, lineterminator='\r\n')
    writer.writerow(('method', 'comparison_sha256', 'earlier_original_sha256', 'later_original_sha256',
                     'project_page_id', 'title', 'subject', 'access', 'agent', 'earlier_start', 'earlier_end', 'later_start', 'later_end', 'overlap_days',
                     'omitted_utc_weekday', 'days_per_week', 'metric', 'earlier_delta', 'later_delta', 'status'))
    for key in sorted(earlier):
        meta, a = earlier[key]
        other, b = later[key]
        if meta != other or (min(a), max(a), min(b), max(b)) != ('2026-10-18','2026-11-21','2026-11-04','2026-12-08'):
            raise ValueError('incompatible metadata or historical windows')
        overlap = set(a) & set(b)
        if len(overlap) != 18 or any(a[d] != b[d] for d in overlap):
            raise ValueError('shared days disagree')
        title, subject, access, agent = meta
        if (access, agent) != ('all-access', 'user'):
            raise ValueError('incompatible request filters')
        def safe(s):
            return "'"+s if s.lstrip().startswith(('=', '+', '-', '@')) or s.startswith(('\t','\r','\n')) else s
        for omit in (None, *range(7)):
            for metric, x, y in zip(('median', 'previous_week'), deltas(a, omit), deltas(b, omit), strict=True):
                writer.writerow((METHOD, COMPARISON, EARLIER, LATER, f'{key[0]}:{key[1]}', safe(title), safe(subject), access, agent,
                                 min(a), max(a), min(b), max(b), len(overlap), 'none' if omit is None else DAYS[omit],
                                 7 if omit is None else 6, metric, x, y, status(x,y)))
    return out.getvalue().encode('utf-8')


def earlier_members(source, *, retained=False):
    """Select an existing independently pinned transport, never create one."""
    from .m1_30_source_capsule import extract_source_members, unpack
    if retained:
        return unpack(source, EARLIER_CAPSULE, EARLIER)
    return extract_source_members(source, EARLIER)


def later_members(source, *, retained=False):
    """Select the exact pinned local December capsule or original ZIP."""
    from .m1_30_source_capsule import extract_source_members, unpack
    if retained:
        return unpack(source, LATER_CAPSULE, LATER)
    return extract_source_members(source, LATER)


def main(argv=None):
    from .m1_30_signal_csv import _load_verified_members, _write_new_csv
    from .m1_30_window_compare import _index, render_comparison
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('earlier', type=Path)
    parser.add_argument('later', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--earlier-capsule', action='store_true',
                        help='use the exact Git-retained Nov21 source capsule instead of its original ZIP')
    parser.add_argument('--later-capsule', action='store_true',
                        help='use the exact pinned local Dec08 source capsule instead of its original ZIP')
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--comparison-only', action='store_true',
                        help='write the exact pinned 30-row comparison CSV instead of weekday diagnostics')
    output.add_argument('--comparison-html', action='store_true',
                        help='write the exact pinned historical comparison HTML instead of CSV')
    args = parser.parse_args(argv)
    a = _load_verified_members(earlier_members(args.earlier, retained=args.earlier_capsule))
    b = _load_verified_members(later_members(args.later, retained=args.later_capsule))
    comparison = render_comparison(a,b,EARLIER,LATER)
    if sha256(comparison).hexdigest() != COMPARISON:
        raise ValueError('comparison SHA-256 mismatch')
    if args.comparison_html:
        from .m1_30_window_reader import render_html
        result = render_html(comparison)
        if sha256(result).hexdigest() != COMPARISON_HTML:
            raise ValueError('comparison HTML SHA-256 mismatch')
    else:
        result = comparison if args.comparison_only else render(_index(*a)[1], _index(*b)[1])
    _write_new_csv(args.destination, result)


if __name__ == '__main__':
    main()
