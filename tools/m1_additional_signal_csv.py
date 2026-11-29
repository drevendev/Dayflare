"""Export weekly signals from the retained additional ten-title source, offline."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import m1_additional_replay as replay
from .m1_30_signal_csv import render_csv
from .rolling_pageview_source import verify_bundle
from .rolling_window_gate import stamp


def export(destination: Path, capsule: Path = replay.CAPSULE) -> bytes:
    """Verify the pinned source and complete histories before writing a new CSV."""
    destination = Path(destination).absolute()
    replay.require(destination.parent.is_dir()
                   and not any(p.is_symlink() for p in destination.parents)
                   and not destination.exists() and not destination.is_symlink(),
                   'destination must be new')
    with TemporaryDirectory(prefix='.dayflare-additional-csv-', dir=destination.parent) as tmp:
        bundle = Path(tmp) / 'source'
        replay.restore(bundle, capsule)
        proof = verify_bundle(bundle, now=stamp(replay.RETRIEVED))
        replay.require(proof['series'] == 10 and proof['observations'] == 350
                       and proof['candidate_sha256'] == replay.CANDIDATE_SHA,
                       'expected ten verified complete histories')
        candidate = json.loads((bundle / 'candidate.json').read_bytes())
        receipt = json.loads((bundle / 'source-receipt.json').read_bytes())
        replay.require(receipt['observation_start'] == '2026-10-21'
                       and receipt['observation_end'] == '2026-11-24'
                       and receipt['retrieved_at'] == replay.RETRIEVED,
                       'unexpected historical window')
        replay.require([(r['project'], r['page_id']) for r in candidate['series']]
                       == [(s['project'], s['page_id']) for s in receipt['sources']],
                       'source and candidate order mismatch')
        result = render_csv(candidate, receipt)
    with destination.open('xb') as stream:
        stream.write(result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args(argv)
    try:
        export(args.destination)
    except (OSError, ValueError) as exc:
        parser.exit(2, f'ADDITIONAL_SIGNAL_EXPORT_REJECTED: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
