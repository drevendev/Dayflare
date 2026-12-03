"""One fixed, read-only collection for the Nov 29 edition-share diagnostic."""
import argparse
from datetime import date, datetime, timezone
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from . import m1_edition_share as share
from . import rolling_pageview_source as transport


def digest(raw):
    return sha256(raw).hexdigest()


def collect(reader, destination, *, fetch=transport.fetch_once, pause=time.sleep):
    """Four fixed requests; publish no output directory on incomplete evidence."""
    reader = Path(reader)
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise ValueError('destination already exists')
    raw_reader = reader.read_bytes()
    title_counts = share.extract(raw_reader)  # pin before any network call
    end = date.fromisoformat(share.DAYS[-1])
    sources, bodies = [], {}
    for edition, (page_id, title) in share.PAIR.items():
        page = {'project': edition + '.wikipedia', 'page_id': int(page_id), 'title': title}
        requests = ((f'{edition}-aggregate.json', share.endpoint(edition)),
                    (f'{edition}-title.json', transport.endpoint(page['project'], title, share.START, end)))
        for name, url in requests:
            if sources:
                pause(transport.MIN_SPACING_SECONDS)
            requested = datetime.now(timezone.utc).isoformat()
            response = fetch(url)
            if response.status != 200 or not 0 < len(response.body) <= transport.MAX_BODY:
                raise ValueError('invalid successful response')
            raw = response.body
            if name.endswith('-aggregate.json'):
                share.aggregate(raw, edition)
            else:
                observed = transport.parse_pageviews(raw, page, share.START, end)
                if [row['views'] for row in observed] != title_counts[edition]:
                    raise ValueError('provider title history differs from immutable atlas; no replacement')
            bodies[name] = raw
            sources.append({'file': name, 'endpoint': url, 'requested_at': requested,
                            'retrieved_at': datetime.now(timezone.utc).isoformat(),
                            'http_status': response.status, 'body_sha256': digest(raw),
                            'body_bytes': len(raw), 'wire_sha256': response.wire_sha256,
                            'wire_bytes': response.wire_bytes, 'content_encoding': response.content_encoding})
    inputs = {ed: bodies[f'{ed}-aggregate.json'] for ed in share.PAIR}
    report = share.compare(title_counts, inputs)
    # Separate direct reduction of the already validated dated rows; exact ratio oracle.
    for ed in share.PAIR:
        article = json.loads(bodies[f'{ed}-title.json'])['items']
        total = {r['timestamp']: r['views'] for r in json.loads(inputs[ed])['items']}
        for i, week in enumerate(report['editions'][ed]['weeks']):
            rows = article[i*7:i*7+7]
            numerator = sum(r['views'] for r in rows)
            denominator = sum(total[r['timestamp']] for r in rows)
            if (week['title_views'], week['edition_views'], Fraction(week['per_million_exact'])) != (
                    numerator, denominator, Fraction(numerator * 1_000_000, denominator)):
                raise ValueError('independent weekly reduction mismatch')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as scratch:
        stage = Path(scratch) / 'bundle'
        stage.mkdir()
        (stage / 'atlas.html').write_bytes(raw_reader)
        for name, raw in bodies.items():
            (stage / name).write_bytes(raw)
        command = [sys.executable, '-m', 'tools.m1_edition_share', str(stage / 'atlas.html'),
                   '--en-aggregate', str(stage / 'en-aggregate.json'),
                   '--ru-aggregate', str(stage / 'ru-aggregate.json')]
        outputs = {}
        for name, args in [('report.json', []), ('report.html', ['--html'])]:
            payload = subprocess.check_output(command + args, timeout=20)
            if payload != subprocess.check_output(command + args, timeout=20):
                raise ValueError('non-deterministic CLI replay')
            if name.endswith('.json') and json.loads(payload) != report:
                raise ValueError('CLI report mismatch')
            (stage / name).write_bytes(payload)
            outputs[name] = digest(payload)
        receipt = {'schema': 'dayflare.edition-share-evidence.v1',
                   'status': 'UNPUBLISHED_RUNTIME_REPORTED_NOT_INDEPENDENTLY_AUTHENTICATED',
                   'observation_start': share.DAYS[0], 'observation_end': share.DAYS[-1],
                   'atlas_sha256': digest(raw_reader), 'title_days_matched': 70,
                   'aggregate_days_validated': 70, 'sources': sources, 'outputs': outputs}
        (stage / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
        if destination.exists() or destination.is_symlink():
            raise ValueError('destination appeared during collection')
        stage.rename(destination)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reader', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    print(json.dumps(collect(args.reader, args.destination), indent=2))


if __name__ == '__main__':
    main()
