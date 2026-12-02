"""Complete-cohort guard for the separate ten-title acquisition.

Only call after the canonical discovery/bundle/source verifiers. These checks
bind the independently observed IDs and exact titles to this editorial cohort;
they do not authenticate provider origin or establish historical identity.
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / 'examples/m1_curated_additional_10_enru.json'
# Minimum accepted publication boundary: #385/#389, immutable gh-pages
# ec89e1f3d0482f8ab851f4cf0db617d0137ff63e, release-manifest.json
# auxiliary_additional_nov28 (blob f38da4b0d6eb9a42390992f7fbc27bb72af7786f).
# Fixed reviewed floor, not a live pointer or a replacement for the retained cohort.
PUBLISHED_REFRESH_FLOOR = ('2026-11-28', '2026-12-01T14:25:53Z')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_bytes())


def gate(curated, report, selected, handoff):
    expected_titles = {(r['project'], r['title'].replace(' ', '_')): r['subject']
                       for r in curated['pages']}
    require(len(expected_titles) == 10 and report['requested_count'] == 10
            and report['candidate_count'] == 10 and report['excluded_count'] == 0
            and len(report['attempts']) == 10, 'Incomplete title discovery')
    require(all(r['status'] == 'candidate' for r in report['attempts']),
            'Excluded title must remain excluded')
    discovered = {(r['project'], r['requested_title'].replace(' ', '_'), r['page_id'])
                  for r in report['attempts']}
    actual = {(r['project'], r['title'].replace(' ', '_'), r['page_id']) for r in selected}
    require(len(discovered) == 10 and len(actual) == len(selected) == 10
            and len({(p, i) for p, _, i in discovered}) == 10
            and actual == discovered
            and {(p, t) for p, t, _ in actual} == set(expected_titles),
            'Exact independently re-queried identity/title mismatch')
    require(all(r['subject'] == expected_titles[(r['project'], r['title'].replace(' ', '_'))]
                for r in selected), 'Subject mismatch')
    require(Counter((r['project'], r['subject']) for r in selected) ==
            Counter({(p, s): 1 for p in ('en.wikipedia', 'ru.wikipedia')
                     for s in ('culture', 'books', 'games', 'science', 'sport')}),
            'Incomplete subject/edition coverage')
    require(handoff['candidate_count'] == 10 and handoff['excluded_count'] == 0
            and handoff['metric_scope'] == 'title_scoped_views_not_stable_page_id_history',
            'Invalid handoff scope')


def source(root):
    handoff = root / 'additional-handoff/seeds.json'
    bundle = root / 'additional-source'
    require(handoff.read_bytes() == (bundle / 'seeds.json').read_bytes(), 'Source seed mismatch')
    rows = load(bundle / 'candidate.json')['series']
    receipt = load(bundle / 'source-receipt.json')
    require(len(rows) == 10 and all(len(r['daily']) == 35 for r in rows)
            and receipt['requests_attempted'] == 10
            and receipt['provenance_status'] == 'runtime_reported_transport_not_independently_authenticated'
            and receipt['publication_status'] == 'LOCAL_EVIDENCE_ONLY_NOT_PUBLISHED',
            'Incomplete or mislabelled source')


def retained_refresh_reference():
    """Read the pinned historical source, not a mutable run artifact."""
    from tools.m1_additional_replay import members
    raw = members()
    return json.loads(raw['seeds.json']), json.loads(raw['candidate.json'])


def refresh_gate(seed, previous_seed, previous_candidate, *, now):
    """Reject a changed cohort or non-advancing window before Analytics calls."""
    from tools.rolling_pageview_source import check_seed
    from tools.rolling_window_gate import day, stamp

    require(type(now) is datetime and now.tzinfo is not None
            and now.utcoffset() == timedelta(0), 'UTC refresh clock required')
    old_time = stamp(previous_candidate['retrieved_at'])
    old = check_seed(previous_seed, now=old_time)
    new = check_seed(seed, now=now)
    require(len(old) == len(new) == 10 and old == new,
            'Retained exact title/ID/subject cohort changed; review separately')
    require(seed['method_version'] == previous_seed['method_version']
            == previous_candidate['method_version']
            and seed['provider_lag_days'] == previous_seed['provider_lag_days']
            == previous_candidate['provider_lag_days'],
            'Refresh method or provider lag changed; review separately')
    end = now.date() - timedelta(days=seed['provider_lag_days'] + 1)
    require(now > old_time and end > day(previous_candidate['observation_end']),
            'Refresh must advance both retrieval and observation window')
    return end


def refresh_window(seed, candidate, previous_seed, previous_candidate):
    """Post-verify the actual window after canonical source verification."""
    from tools.rolling_window_gate import day, stamp

    end = refresh_gate(seed, previous_seed, previous_candidate,
                       now=stamp(candidate['retrieved_at']))
    require(day(candidate['observation_end']) == end
            and candidate['method_version'] == seed['method_version']
            and candidate['provider_lag_days'] == seed['provider_lag_days'],
            'Collected refresh window/method does not match the verified seed')

    return end


def require_after_published(end, now):
    """Prevent a repeated or older already-published window from refreshing."""
    from tools.rolling_window_gate import day, stamp

    floor_end, floor_time = PUBLISHED_REFRESH_FLOOR
    require(end > day(floor_end) and now > stamp(floor_time),
            'Refresh must advance beyond the accepted published window and retrieval')
    return end


def next_refresh_gate(seed, previous_seed, previous_candidate, *, now):
    end = refresh_gate(seed, previous_seed, previous_candidate, now=now)
    return require_after_published(end, now)


def next_refresh_window(seed, candidate, previous_seed, previous_candidate):
    from tools.rolling_window_gate import stamp

    end = refresh_window(seed, candidate, previous_seed, previous_candidate)
    return require_after_published(end, stamp(candidate['retrieved_at']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('gate', 'source', 'failure', 'refresh-gate', 'refresh-source'))
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    root = args.root
    if args.mode == 'gate':
        gate(load(SEED), load(root / 'additional-title/discovery-report.json'),
             load(root / 'additional-handoff/seeds.json')['pages'],
             load(root / 'additional-handoff/handoff.json'))
    elif args.mode == 'source':
        source(root)
    elif args.mode in ('refresh-gate', 'refresh-source'):
        previous_seed, previous_candidate = retained_refresh_reference()
        seed = load(root / 'additional-handoff/seeds.json')
        if args.mode == 'refresh-gate':
            next_refresh_gate(seed, previous_seed, previous_candidate,
                              now=datetime.now(timezone.utc))
        else:
            source(root)
            next_refresh_window(seed, load(root / 'additional-source/candidate.json'),
                                previous_seed, previous_candidate)
    else:
        from tools.rolling_pageview_source import verify_failure_receipt
        proof = verify_failure_receipt(root / 'additional-source.failure.json')
        require(not (root / 'additional-source').exists()
                and proof['seed_sha256'] == sha256(
                    (root / 'additional-handoff/seeds.json').read_bytes()).hexdigest(),
                'Failure receipt/source seed mismatch')


if __name__ == '__main__':
    main()
