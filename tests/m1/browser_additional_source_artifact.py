"""Verify the retained #359 cohort and exercise its archived and rebuilt readers.
No provider requests, release promotion, or live-site claim.
"""
import csv
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Thread
from urllib.parse import parse_qs, urljoin, urlsplit
from zipfile import ZipFile

SOURCE = '47f789ce1d09c7597ab27f71a936233c35daea770e8f914301c1925b60a10c42'
PREVIEW = '4b7e2d56d7261339b69c0ca2b63fb905f5cfb697d60f7966df61d1189962ef7e'
DATASET = '4cde167a050fdb0a9d50a1804137f0a0b848f9e3d6ad3cff5f47531c61cac149'
HTML = 'b0703ae3efb6c4c2880aa88fca2a6e177a437d1952063a6d999fc99db0f56305'
IDS = {'en.wikipedia': (6644, 23579, 48193, 333987, 7239234),
       'ru.wikipedia': (7817, 36225, 83471, 149670, 1016844)}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def unpack(path, pin, names, target):
    assert digest(path) == pin
    with ZipFile(path) as archive:
        entries = archive.infolist()
        assert len(entries) == len(names) and {e.filename for e in entries} == names
        assert sum(e.file_size for e in entries) < 2_000_000
        assert archive.testzip() is None
        target.mkdir(parents=True, exist_ok=False)
        for name in sorted(names):
            dest = target / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(archive.read(name))


# Separately pinned accepted-master refresh; never read trust pins from an archive.
REFRESH_SOURCE = '29a6daadcef31c2154442eb11a05cdff099f23989147f184b2e5aaa5def58ef9'
REFRESH_PREVIEW = '802769c3460edb6c2b4893a1d8957f44464984bf2b09f6b8bfc5ede4eefff6a3'
REFRESH_DATASET = 'b8183b63960d5b1b4c9d022d322d6902cf5ff7cee9f0bdcfe0fbed12db16ac59'
REFRESH_HTML = 'b5087083638922b1f2e78f59cbafb1544d36b8abce7e85d52f3848380f8c14ab'


NOV28_SOURCE = 'b1f24ce8c3d4bce55e43779e51190e6571c1315abcc7a710ab1d0e3bc7a6dca9'
NOV28_PREVIEW = 'a30ae116235946ab0ab4b28b5b2b8e307959a9e382e440a62990be61ec4d20c8'
NOV28_DATASET = '49d9d1e546c7f269493b194eb86fc4bcdd04703f66a871ac48d03275a4fc38de'
NOV28_HTML = 'd32497656ea49a745ef1adab9f450be15844b2857fd9e7ebbf5427a62b862305'


NOV29_SOURCE = '6ac0e31b18a5b8fa3d05ba3342615da7ea52190e41d8d2c681f0a4ec3351006c'
NOV29_PREVIEW = '19f7d06a3604e128bb04fc4142bee70848dbd7c17788196372bd7619d60fb35d'
NOV29_DATASET = 'ec37370cd844033d6299fa72de1422886bec6234327412b280addacf1961a49c'
NOV29_HTML = 'e3e8ec198640ca1c1d19fbb276cbda4d52413f2e35781e4e867b9daa43337d0b'
NOV29_HOSTED_HTML = '825d716ac7711b61c067fc53a9beeeab659fc10d6d0d3e03dd938d4c792a2a9e'


# Separate #404 signal cohort. Pins come from accepted-master artifacts and the
# independent replay in #14, never from untrusted archive metadata.
SIGNAL_PINS = (
    'aa5b195a5aea5980d67759ee97513f6d45e0f8e69cb4daa566ce80439bc2a37c',
    'bcc768d6e98426537ae1585a717959995483572e7b21f6f00ff8d9b4d36fd08f',
    '9541891b7f2146affe2e6d72866b68d17fde3f2c165c29f4b037a8e3d6ea7544',
    '4edacbfe5bfa90084322dc4e58b7f8d71d1f4795f68cd71eca9c109973da8248',
    '2026-12-01', '2026-12-04T05:25:52Z',
)
SIGNAL_IDS = {'en.wikipedia': (4444, 7021, 316480, 506291, 758512),
              'ru.wikipedia': (125662, 267579, 1809884, 2019476, 2214990)}
SIGNAL_WEEKS = {
    'detail-en-wikipedia-4444': [3464, 3283, 4278, 2979, 2997],
    'detail-en-wikipedia-7021': [490, 569, 608, 561, 917],
    'detail-en-wikipedia-316480': [431, 446, 479, 484, 474],
    'detail-en-wikipedia-506291': [790, 894, 971, 734, 778],
    'detail-en-wikipedia-758512': [810, 728, 800, 809, 726],
    'detail-ru-wikipedia-125662': [760, 812, 940, 828, 760],
    'detail-ru-wikipedia-267579': [72, 80, 75, 68, 52],
    'detail-ru-wikipedia-1809884': [128, 99, 118, 121, 112],
    'detail-ru-wikipedia-2019476': [92, 32, 62, 52, 48],
    'detail-ru-wikipedia-2214990': [56, 49, 55, 62, 73],
}
SIGNAL_OPPOSITE = {'detail-en-wikipedia-4444', 'detail-en-wikipedia-316480',
                   'detail-en-wikipedia-506291'}


DEC03_PINS = (
    '99a386e984d3e15e1ef8b06ab8fa125b3d785fbad83dbfb6d55301948af4ee5b',
    'd6fd4b5df72b72944d53bffdb842b679652c16c1336eb6e695c4bb97772550a9',
    'a134455eccaed348dfcef5099d9b44505dd0a3aaea0cf00a837b6cd73b0d4f41',
    '967a4646d61e9bd454d8011e0b5cf6fe577b7481abf4d71a7d619a2a0f3c1c6b',
    '2026-12-03', '2026-12-06T15:20:52Z',
)
DEC03_HOSTED_HTML = '9fd5941e1f2d87fb45be55ecfb0a66038e1db3ba721a721a7c6047747392285c'
DEC03_WEEKS = {
    'detail-en-wikipedia-6644': [3596, 3384, 3217, 3493, 5915],
    'detail-en-wikipedia-23579': [3425, 3434, 3429, 3084, 3291],
    'detail-en-wikipedia-48193': [3580, 3755, 3812, 3564, 3914],
    'detail-en-wikipedia-333987': [8750, 8499, 8621, 8334, 9221],
    'detail-en-wikipedia-7239234': [2226, 2851, 2616, 2257, 2280],
    'detail-ru-wikipedia-7817': [791, 959, 926, 783, 891],
    'detail-ru-wikipedia-36225': [6996, 5336, 4989, 5317, 6055],
    'detail-ru-wikipedia-83471': [464, 465, 449, 411, 593],
    'detail-ru-wikipedia-149670': [546, 521, 502, 593, 645],
    'detail-ru-wikipedia-1016844': [231, 264, 226, 280, 244],
}


# Exact #443 accepted-master replay, not an acquisition or historical identity proof.
LOW_VOLUME_PINS = (
    'd917866a29d32fc8734809c3d91402234391baa4312c9bd9dc4ce4b87b8a2285',
    'e05960482578995b1a6299a3d74a26fedfe52e06c218149783d24f047fc45d27',
    '9aef4d8567abab3af9e916cbcf7d0990423a0728d357bd7b63e80e6a608929a5',
    '254ed6d6185643d9879a475e3713287693a6f4dc6b81e9358c5e235488525dc7',
    '2026-12-06', '2026-12-09T16:22:28Z',
)
LOW_VOLUME_IDS = {
    'en.wikipedia': (16824, 506305, 703971, 949096, 15132961),
    'ru.wikipedia': (71037, 126535, 1360495, 1979770, 3733588),
}
LOW_VOLUME_WEEKS = {
    'detail-en-wikipedia-16824': [1510, 1615, 1384, 1358, 1453],
    'detail-en-wikipedia-506305': [296, 279, 299, 275, 305],
    'detail-en-wikipedia-703971': [283, 226, 262, 202, 213],
    'detail-en-wikipedia-949096': [240, 276, 228, 254, 227],
    'detail-en-wikipedia-15132961': [546, 571, 618, 477, 629],
    'detail-ru-wikipedia-71037': [244, 264, 262, 232, 300],
    'detail-ru-wikipedia-126535': [70, 58, 49, 50, 38],
    'detail-ru-wikipedia-1360495': [81, 70, 71, 42, 67],
    'detail-ru-wikipedia-1979770': [9, 17, 18, 13, 16],
    'detail-ru-wikipedia-3733588': [61, 51, 80, 70, 71],
}
LOW_VOLUME_OPPOSITE = {'detail-en-wikipedia-703971', 'detail-ru-wikipedia-1360495'}
LOW_VOLUME_ZERO = ('2026-11-02', '2026-11-04', '2026-11-11')


def cohort_ids(refresh):
    if refresh == 'low-volume':
        return LOW_VOLUME_IDS
    return SIGNAL_IDS if refresh == 'signal' else IDS


def opposite_ids(refresh):
    if refresh == 'low-volume':
        return LOW_VOLUME_OPPOSITE
    if refresh == 'dec03':
        return {'detail-en-wikipedia-23579', 'detail-en-wikipedia-7239234'}
    if refresh == 'signal':
        return SIGNAL_OPPOSITE
    return {'detail-en-wikipedia-48193' if refresh == 'nov29' else 'detail-ru-wikipedia-36225'}


def pins(refresh):
    if refresh == 'low-volume':
        return LOW_VOLUME_PINS
    if refresh == 'dec03':
        return DEC03_PINS
    if refresh == 'signal':
        return SIGNAL_PINS
    if refresh == 'nov29':
        return (NOV29_SOURCE, NOV29_PREVIEW, NOV29_DATASET, NOV29_HTML,
                '2026-11-29', '2026-12-02T14:26:41Z')
    if refresh == 'nov28':
        return (NOV28_SOURCE, NOV28_PREVIEW, NOV28_DATASET, NOV28_HTML,
                '2026-11-28', '2026-12-01T14:25:53Z')
    if refresh is True:
        return (REFRESH_SOURCE, REFRESH_PREVIEW, REFRESH_DATASET, REFRESH_HTML,
                '2026-11-26', '2026-11-29T15:19:59Z')
    assert refresh is False
    return (SOURCE, PREVIEW, DATASET, HTML,
            '2026-11-24', '2026-11-27T17:20:31Z')


def prepare(root, *, refresh=False):
    source, preview, dataset, html, _, _ = pins(refresh)
    unpack(root / 'source.zip', source, {'candidate.json', 'seeds.json', 'source-receipt.json'} |
           {f'raw/{p}.{i}.json' for p, ids in cohort_ids(refresh).items() for i in ids}, root / 'source')
    unpack(root / 'preview.zip', preview, {'index.html', 'preview-manifest.json'}, root / 'archived')
    assert digest(root / 'source/candidate.json') == dataset
    assert digest(root / 'archived/index.html') == html
    assert json.loads((root / 'archived/preview-manifest.json').read_bytes())['candidate_sha256'] == dataset
    assert len(signals(root, refresh=refresh)) == 10
    print('PASS pinned original source and preview, 10 exact IDs and 350 daily values')


def signals(root, *, refresh=False):
    candidate = json.loads((root / 'source/candidate.json').read_bytes())
    assert candidate['observation_end'] == pins(refresh)[4]
    assert candidate['retrieved_at'] == pins(refresh)[5]
    rows = {}
    for row in candidate['series']:
        p, i = row['project'], row['page_id']
        assert i in cohort_ids(refresh)[p] and row['access'] == 'all-access' and row['agent'] == 'user'
        daily = [d['views'] for d in row['daily']]
        assert len(daily) == 35 and all(type(x) is int and x >= 0 for x in daily)
        weeks = [sum(daily[j:j+7]) for j in range(0, 35, 7)]
        ordered = sorted(weeks[:4])
        key = f'detail-{p.replace(".", "-")}-{i}'
        assert key not in rows
        rows[key] = (weeks, 2*weeks[-1]-ordered[1]-ordered[2], weeks[-1]-weeks[-2])
    assert len(rows) == 10
    assert {k for k, (_, d, s) in rows.items() if d*s < 0} == opposite_ids(refresh)
    if refresh == 'low-volume':
        assert {k: weeks for k, (weeks, _, _) in rows.items()} == LOW_VOLUME_WEEKS
        assert rows['detail-ru-wikipedia-1979770'] == ([9, 17, 18, 13, 16], 2, 3)
        zeros = {(r['project'], r['page_id'], d['date'])
                 for r in candidate['series'] for d in r['daily'] if d['views'] == 0}
        assert zeros == {('ru.wikipedia', 1979770, date) for date in LOW_VOLUME_ZERO}
    if refresh == 'dec03':
        assert {k: weeks for k, (weeks, _, _) in rows.items()} == DEC03_WEEKS
    if refresh == 'signal':
        assert {k: weeks for k, (weeks, _, _) in rows.items()} == SIGNAL_WEEKS
    if refresh == 'nov29':
        opposite = next(iter(opposite_ids(refresh)))
        assert rows[opposite] == ([4020, 3602, 3787, 3721, 3748], -12, 27)
        assert rows['detail-en-wikipedia-6644'] == ([3876, 3295, 3221, 3348, 5745], 4847, 2397)
        curling = next(row for row in candidate['series']
                       if row['project'] == 'en.wikipedia' and row['page_id'] == 6644)
        assert [d['date'] for d in curling['daily']][-3:] == ['2026-11-27', '2026-11-28', '2026-11-29']
        assert curling['daily'][-1]['views'] == 590
        assert curling['daily'][-3]['views'] == max(d['views'] for d in curling['daily'][-7:]) == 2194
    if refresh == 'nov28':
        assert rows['detail-en-wikipedia-6644'] == ([3664, 3462, 3219, 3316, 5633], 4488, 2317)
        curling = next(row for row in candidate['series']
                       if row['project'] == 'en.wikipedia' and row['page_id'] == 6644)
        assert [d['date'] for d in curling['daily']][-2:] == ['2026-11-27', '2026-11-28']
        assert curling['daily'][-2]['views'] == max(d['views'] for d in curling['daily'][-7:]) == 2194
    return rows


COPY = (
    ('dated attention atlas (local preview)', 'dated attention atlas (historical snapshot)'),
    ('LOCAL EVIDENCE — UPSTREAM ORIGIN NOT INDEPENDENTLY VERIFIED',
     'HISTORICAL SNAPSHOT — UPSTREAM ORIGIN NOT INDEPENDENTLY VERIFIED'),
    ('This is an offline preview, <strong>not</strong> a public release, live feed, ',
     'This dated snapshot is <strong>not</strong> a live feed, '),
    ('A rolling preview is not a live publication.', 'A dated snapshot is not a live feed.'),
)
REBUILT = '7ec50e81514b4a9ea7e8331cb56f000521faca5af35cc495313439c9a5f0081b'


def verify_edition(offline, hosted, original, manifest, *, refresh=False):
    offline_pin = pins(refresh)[3] if refresh else REBUILT
    dataset = pins(refresh)[2]
    assert sha256(offline).hexdigest() == offline_pin
    expected = offline.decode('utf-8')
    for old, new in COPY:
        assert expected.count(old) == 1
        expected = expected.replace(old, new)
    assert hosted == expected.encode('utf-8')
    if refresh == 'dec03':
        assert sha256(hosted).hexdigest() == DEC03_HOSTED_HTML
    if refresh == 'nov29':
        assert sha256(hosted).hexdigest() == NOV29_HOSTED_HTML
    assert original['html_sha256'] == offline_pin
    assert original['publication_status'] == 'LOCAL_PREVIEW_NOT_PUBLISHED'
    assert original['candidate_sha256'] == dataset
    assert original['series'] == 10 and original['observation_end'] == pins(refresh)[4]
    assert original['retrieved_at'] == pins(refresh)[5]
    assert original['provenance_status'] == 'runtime_reported_transport_not_independently_authenticated'
    assert manifest == dict(original, html_sha256=sha256(hosted).hexdigest(),
                            publication_status='HOSTED_EDITION_CANDIDATE_NOT_PUBLISHED')


def prepare_hosted(root, *, refresh=False):
    assert root.name == 'Dayflare'
    assert digest(root / 'source/candidate.json') == (pins(refresh)[2])
    assert len(signals(root, refresh=refresh)) == 10
    offline, hosted = ((root / name / 'index.html').read_bytes()
                       for name in ('offline', 'edition'))
    original, manifest = (json.loads((root / name / 'preview-manifest.json').read_bytes())
                          for name in ('offline', 'edition'))
    verify_edition(offline, hosted, original, manifest, refresh=refresh)
    for name in ('index.html', 'preview-manifest.json'):
        assert (root / 'edition' / name).read_bytes() == (root / 'repeat' / name).read_bytes()
    # Fail closed on a changed observation/visitor byte or a changed metadata field.
    for changed_html, changed_manifest in (
            (hosted + b' ', manifest),
            (hosted, dict(manifest, candidate_sha256='0' * 64)),
            (hosted, dict(manifest, publication_status='LIVE_VERIFIED')),
    ):
        try:
            verify_edition(offline, changed_html, original, changed_manifest, refresh=refresh)
        except AssertionError:
            pass
        else:
            raise AssertionError('mutated edition unexpectedly accepted')
    print('PASS two hosted builds, exactly four reviewed copy changes, immutable source and three negative controls',
          manifest['html_sha256'])


def build_refresh_hosted(root, *, refresh=True):
    from tools.rolling_snapshot_preview import export_verified_preview
    from tools.rolling_window_gate import stamp

    assert root.name == 'Dayflare'
    prepare(root, refresh=refresh)
    now = stamp(pins(refresh)[5])
    for name in ('offline', 'edition', 'repeat'):
        export_verified_preview(root / 'source', root / name, now=now,
                                historical_edition=name != 'offline')
    for name in ('index.html', 'preview-manifest.json'):
        assert (root / 'offline' / name).read_bytes() == (root / 'archived' / name).read_bytes()
    prepare_hosted(root, refresh=refresh)


def browser(root, *, hosted=False, refresh=False):
    from playwright.sync_api import sync_playwright, expect
    dataset = pins(refresh)[2]
    source = pins(refresh)[0]
    archived_html = pins(refresh)[3]
    rows = signals(root, refresh=refresh)
    matches = opposite_ids(refresh)
    left, right = ('detail-en-wikipedia-4444', 'detail-ru-wikipedia-125662') if refresh == 'signal' else (
        'detail-en-wikipedia-6644', 'detail-en-wikipedia-23579')
    if refresh == 'dec03':
        left, right = 'detail-en-wikipedia-333987', 'detail-ru-wikipedia-36225'
    if refresh == 'low-volume':
        left, right = 'detail-en-wikipedia-15132961', 'detail-ru-wikipedia-1979770'
    if refresh in ('signal', 'dec03', 'low-volume'):
        candidate = json.loads((root / 'source/candidate.json').read_bytes())
        daily_expected = {
            f"detail-{row['project'].replace('.', '-')}-{row['page_id']}":
                [(point['date'], point['views']) for point in row['daily']]
            for row in candidate['series']
        }
    output = root / 'browser'; output.mkdir(exist_ok=False)
    receipts = []
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=str(root.parent if hosted else root)))
    thread = Thread(target=server.serve_forever, daemon=True); thread.start()
    origin = f'http://127.0.0.1:{server.server_port}'
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            for edition in (('edition',) if hosted else ('archived', 'rebuilt')):
                pin = digest(root / edition / 'index.html')
                manifest = json.loads((root / edition / 'preview-manifest.json').read_bytes())
                assert manifest['html_sha256'] == pin and manifest['candidate_sha256'] == dataset
                assert manifest['series'] == 10 and manifest['publication_status'] == (
                    'HOSTED_EDITION_CANDIDATE_NOT_PUBLISHED' if hosted else 'LOCAL_PREVIEW_NOT_PUBLISHED')
                prefix = '/Dayflare' if hosted else ''
                url = f'{origin}{prefix}/{edition}/index.html'
                for width in (320, 390, 1280):
                    context = b.new_context(viewport={'width': width, 'height': 844}, reduced_motion='reduce', service_workers='block')
                    page = context.new_page(); errors = []; external = []
                    page.on('pageerror', lambda e: errors.append(str(e)))
                    page.on('request', lambda r: external.append(r.url) if not r.url.startswith(origin + '/') else None)
                    def visit(address):
                        res = page.goto(address, wait_until='load'); assert res and res.status == 200
                        assert sha256(res.body()).hexdigest() == pin
                    def visible(selector):
                        return set(page.locator(selector).evaluate_all('es => es.map(e => e.dataset.series)'))
                    def reset_signal_filters():
                        # Native reset restores controls first; the renderer schedules
                        # changed() on the next task. Wait for the observable full cohort.
                        page.locator('#atlas-filters button[type=reset]').click()
                        expect(page.locator('#atlas-query')).to_have_value('')
                        expect(page.locator('#atlas-edition')).to_have_value('all')
                        expect(page.locator('#atlas-step-direction')).to_have_value('all')
                        expect(page.locator('.card:not([hidden])')).to_have_count(len(rows))
                        expect(page.locator('#compare-table tbody tr:not([hidden])')).to_have_count(len(rows))
                        assert visible('.card:not([hidden])') == visible('#compare-table tbody tr:not([hidden])') == set(rows)
                    def shot(name):
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                        file = output / f'{edition}-{width}-{name}.png'; page.screenshot(path=str(file))
                        receipts.append({'file': file.name, 'sha256': digest(file)})
                    visit(url)
                    assert visible('.card:not([hidden])') == set(rows)
                    expect(page.locator('article .scroll tbody tr')).to_have_count(350)
                    warning = page.locator('.warning')
                    expect(warning).to_contain_text('HISTORICAL SNAPSHOT' if hosted else 'LOCAL EVIDENCE')
                    if hosted:
                        expect(warning).to_contain_text('UPSTREAM ORIGIN NOT INDEPENDENTLY VERIFIED')
                        expect(warning).to_contain_text('not a live feed')
                        assert 'offline preview' not in warning.inner_text()
                    actual = page.locator('.card').evaluate_all('es => es.map(e => ({...e.dataset}))')
                    assert {x['series']: (int(x['delta2']), int(x['weekStep'])) for x in actual} == {k:(d,s) for k,(_,d,s) in rows.items()}
                    page.keyboard.press('Tab'); expect(page.locator('a.skip')).to_be_focused()
                    page.keyboard.press('Enter'); expect(page).to_have_url(url+'#main')
                    shot('all')
                    if refresh == 'nov28':
                        detail = page.locator('#detail-en-wikipedia-6644')
                        expect(detail.locator('.metrics')).to_contain_text('5,633')
                        expect(detail.locator('.metrics')).to_contain_text('3,389')
                        expect(detail.locator('.metrics')).to_contain_text('+2,244')
                        daily = detail.locator('#day-detail-en-wikipedia-6644-2026-11-27')
                        expect(daily.locator('td')).to_have_text('2,194')
                        detail.locator('.daily-curve').scroll_into_view_if_needed(); shot('curling-chart')
                        daily.scroll_into_view_if_needed(); shot('curling-exact-day')
                    if refresh == 'nov29':
                        detail = page.locator('#detail-en-wikipedia-6644')
                        expect(detail.locator('.metrics')).to_contain_text('5,745')
                        expect(detail.locator('.metrics')).to_contain_text('3,321.5')
                        expect(detail.locator('.metrics')).to_contain_text('+2,423.5')
                        daily = detail.locator('#day-detail-en-wikipedia-6644-2026-11-29')
                        expect(daily.locator('td')).to_have_text('590')
                        detail.locator('.daily-curve').scroll_into_view_if_needed(); shot('curling-chart')
                        daily.scroll_into_view_if_needed(); shot('curling-exact-day')
                    if refresh == 'low-volume':
                        detail = page.locator('#detail-ru-wikipedia-1979770')
                        expect(detail.locator('.metrics')).to_contain_text('16')
                        for date in LOW_VOLUME_ZERO:
                            point = detail.locator(f'#day-detail-ru-wikipedia-1979770-{date}')
                            expect(point.locator('td')).to_have_text('0')
                        point = detail.locator(f'#day-detail-ru-wikipedia-1979770-{LOW_VOLUME_ZERO[0]}')
                        point.scroll_into_view_if_needed()
                        expect(point).to_be_visible()
                        shot('explicit-zero')
                    page.locator('#atlas-query').fill('no-matching-additional-test-123')
                    expect(page.locator('#atlas-empty')).to_be_visible(); shot('empty')
                    if refresh == 'signal':
                        reset_signal_filters()
                        page.locator('#atlas-edition').select_option('ru.wikipedia')
                        assert visible('.card:not([hidden])') == {k for k in rows if k.startswith('detail-ru-')}
                        page.locator('#atlas-edition').select_option('en.wikipedia')
                        page.locator('#atlas-query').fill('Bandy')
                        assert visible('.card:not([hidden])') == {left}
                        reset_signal_filters()
                    elif refresh == 'low-volume':
                        reset_signal_filters()
                        page.locator('#atlas-edition').select_option('ru.wikipedia')
                        expect(page.locator('.card:not([hidden])')).to_have_count(5)
                        page.locator('#atlas-query').fill('Dungeon Crawl')
                        expect(page.locator('.card:not([hidden])')).to_have_count(1)
                        assert visible('.card:not([hidden])') == {right}
                        reset_signal_filters()
                    else:
                        page.locator('#atlas-filters button[type=reset]').click()
                    selector = page.locator('#atlas-step-direction'); selector.focus(); selector.press('End')
                    expect(selector).to_have_value('opposite')
                    assert visible('.card:not([hidden])') == visible('#compare-table tbody tr:not([hidden])') == matches
                    fit = selector.evaluate('''el => {const s=getComputedStyle(el), c=document.createElement('canvas').getContext('2d'); c.font=[s.fontStyle,s.fontWeight,s.fontSize,s.fontFamily].join(' '); return {text:el.selectedOptions[0].textContent, measured:c.measureText(el.selectedOptions[0].textContent).width, available:el.clientWidth-parseFloat(s.paddingLeft)-parseFloat(s.paddingRight)-24};}''')
                    print(edition, width, 'label', fit)
                    if edition in ('rebuilt', 'edition'):
                        assert fit['measured'] <= fit['available'], fit
                    selector.scroll_into_view_if_needed(); shot('opposite')
                    with page.expect_download() as download:
                        page.locator('#compare-week-changes-csv').click()
                    with download.value.path().open(encoding='utf-8-sig', newline='') as stream:
                        exported = list(csv.DictReader(stream))
                    assert len(exported) == 5 * len(matches)
                    assert {r['snapshot_series_key'] for r in exported} == matches
                    for key in matches:
                        assert [int(r['weekly_requests']) for r in exported
                                if r['snapshot_series_key'] == key] == rows[key][0]
                    assert all(r['dataset_sha256'] == dataset for r in exported)
                    shared = urljoin(page.url, page.locator('#atlas-filter-link').get_attribute('href'))
                    assert parse_qs(urlsplit(shared).query)['af_step'] == ['opposite']; visit(shared)
                    assert visible('.card:not([hidden])') == matches
                    if refresh in ('signal', 'low-volume'):
                        reset_signal_filters()
                    else:
                        page.locator('#atlas-filters button[type=reset]').click()
                    page.locator('#pair-left').select_option(left); page.locator('#pair-right').select_option(right)
                    def pair():
                        table = page.locator('#pair-table tbody tr'); expect(table).to_have_count(2)
                        for i,k in enumerate((left,right)):
                            assert table.nth(i).get_attribute('data-series') == k
                            assert [int(s.replace(',','')) for s in table.nth(i).locator('td').all_inner_texts()[:5]] == rows[k][0]
                        expect(page.locator('#pair-changes-table tbody tr')).to_have_count(5)
                        expect(page.locator('#pair-daily-charts svg')).to_have_count(2)
                    pair(); page.locator('#pair-output').scroll_into_view_if_needed(); shot('pair')
                    if refresh in ('signal', 'dec03', 'low-volume'):
                        expect(page.locator('#pair-status')).to_contain_text(
                            'does not establish cross-edition entity equivalence')
                        with page.expect_download() as download:
                            page.locator('#pair-daily-csv').click()
                        with download.value.path().open(encoding='utf-8-sig', newline='') as stream:
                            daily = list(csv.DictReader(stream))
                        assert len(daily) == 70
                        assert {r['snapshot_series_key'] for r in daily} == {left, right}
                        assert all(r['dataset_sha256'] == dataset for r in daily)
                        for key in (left, right):
                            assert [(r['utc_date'], int(r['daily_requests'])) for r in daily
                                    if r['snapshot_series_key'] == key] == daily_expected[key]
                    shared = urljoin(page.url, page.locator('#pair-share').get_attribute('href'))
                    assert parse_qs(urlsplit(shared).query)['af_dataset'] == [dataset]; visit(shared); pair()
                    if refresh in ('signal', 'dec03', 'low-volume'):
                        params = parse_qs(urlsplit(shared).query)
                        assert params['af_left'] == [left] and params['af_right'] == [right]
                    visit(shared.replace(dataset, '0'*64)); expect(page.locator('#pair-output')).to_be_hidden()
                    assert not errors and not external, (errors,external); context.close()
            b.close()
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=5)
    receipt = {'status': 'LOCAL_HTTP_NOT_PUBLISHED', 'source_zip_sha256': source,
               'dataset_sha256': dataset, 'screenshots': receipts}
    if hosted:
        assert len(receipts) == (18 if refresh in ('nov28', 'nov29') else 15 if refresh == 'low-volume' else 12)
        receipt.update(status='HOSTED_EDITION_LOCAL_HTTP_NOT_PUBLISHED',
                       html_sha256=digest(root / 'edition/index.html'),
                       manifest_sha256=digest(root / 'edition/preview-manifest.json'),
                       offline_html_sha256=pins(refresh)[3] if refresh else REBUILT, reproducible_builds=2,
                       route='/Dayflare/edition/index.html')
    else:
        receipt.update(archived_html_sha256=archived_html, rebuilt_html_sha256=digest(root/'rebuilt/index.html'))
    if refresh == 'dec03':
        receipt.update(opposite_matches=sorted(matches), filtered_export_rows=10,
                       pair=[left, right], pair_daily_export_rows=70, weekly_counts=DEC03_WEEKS)
    if refresh == 'signal':
        receipt.update(opposite_matches=sorted(matches), filtered_export_rows=15,
                       pair=[left, right], pair_daily_export_rows=70,
                       weekly_counts=SIGNAL_WEEKS)
    if refresh == 'low-volume':
        receipt.update(opposite_matches=sorted(matches), filtered_export_rows=10,
                       pair=[left, right], pair_daily_export_rows=70,
                       weekly_counts=LOW_VOLUME_WEEKS, observed_zero_dates=list(LOW_VOLUME_ZERO))
    (output/'receipt.json').write_text(json.dumps(receipt, sort_keys=True)+'\n')


if __name__ == '__main__':
    assert len(sys.argv) == 3 and sys.argv[1] in ('prepare','browser','prepare-hosted','browser-hosted','prepare-refresh','browser-refresh','prepare-hosted-refresh','browser-hosted-refresh','prepare-hosted-nov28','browser-hosted-nov28','prepare-hosted-nov29','browser-hosted-nov29','prepare-hosted-signal','browser-hosted-signal','prepare-hosted-dec03','browser-hosted-dec03','prepare-hosted-low-volume','browser-hosted-low-volume')
    root = Path(sys.argv[2]).resolve()
    {'prepare': prepare, 'browser': browser, 'prepare-hosted': prepare_hosted,
     'browser-hosted': lambda path: browser(path, hosted=True),
     'prepare-refresh': lambda path: prepare(path, refresh=True),
     'browser-refresh': lambda path: browser(path, refresh=True),
     'prepare-hosted-refresh': build_refresh_hosted,
     'browser-hosted-refresh': lambda path: browser(path, hosted=True, refresh=True),
     'prepare-hosted-nov28': lambda path: build_refresh_hosted(path, refresh='nov28'),
     'browser-hosted-nov28': lambda path: browser(path, hosted=True, refresh='nov28'),
     'prepare-hosted-nov29': lambda path: build_refresh_hosted(path, refresh='nov29'),
     'browser-hosted-nov29': lambda path: browser(path, hosted=True, refresh='nov29'),
     'prepare-hosted-signal': lambda path: build_refresh_hosted(path, refresh='signal'),
     'browser-hosted-signal': lambda path: browser(path, hosted=True, refresh='signal'),
     'prepare-hosted-dec03': lambda path: build_refresh_hosted(path, refresh='dec03'),
     'browser-hosted-dec03': lambda path: browser(path, hosted=True, refresh='dec03'),
     'prepare-hosted-low-volume': lambda path: build_refresh_hosted(path, refresh='low-volume'),
     'browser-hosted-low-volume': lambda path: browser(path, hosted=True, refresh='low-volume')}[sys.argv[1]](root)
