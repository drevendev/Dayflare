"""Anonymous public Pages acceptance; separate from staged HTTP and deployment."""
from __future__ import annotations

import argparse
import csv
import io
from hashlib import sha256
from urllib.parse import parse_qs, urljoin, urlsplit
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path

import browser_dated_niche_pages as dated
from browser_runner import launch_chromium
from playwright.sync_api import sync_playwright, expect
from tools.verify_public_release import (
    verify, V2_MANIFEST_SHA256, V2_ROUTE, V2_SHA256,
    LATEST_MANIFEST_SHA256, LATEST_ROUTE_PINS, LATEST_ATLAS, LATEST_DIAGNOSTIC,
    NOV29_MANIFEST_SHA256, NOV29_ROUTE, NOV29_SHA256, NOV29_RECEIPT,
    COMPACT_MANIFEST_SHA256, COMPACT_CSS_SHA256, COMPACT_ROOT_SHA256,
    NICHE_ROUTE, NICHE_SHA256,
    EDITION_SHARE_MANIFEST_SHA256, EDITION_SHARE_ROUTE, EDITION_SHARE_SHA256,
    EDITION_SHARE_ROOT_SHA256, EDITION_SHARE_CSS_SHA256,
    SIGNAL_MANIFEST_SHA256, SIGNAL_ROUTE, SIGNAL_SHA256, SIGNAL_ROOT_SHA256, SIGNAL_CSS_SHA256,
    DEC1_WEEKDAY_MANIFEST_SHA256, DEC1_WEEKDAY_ROUTE, DEC1_WEEKDAY_SHA256,
    DEC1_WEEKDAY_ROOT_SHA256, DEC1_WEEKDAY_CSS_SHA256,
    DEC03_MANIFEST_SHA256, DEC03_ROUTE, DEC03_SHA256, DEC03_ROOT_SHA256, DEC03_CSS_SHA256,
    DEC03_WEEKDAY_MANIFEST_SHA256, DEC03_WEEKDAY_ROUTE, DEC03_WEEKDAY_SHA256,
    DEC03_WEEKDAY_ROOT_SHA256, DEC03_WEEKDAY_CSS_SHA256,
    WEEKDAY_CSV_MANIFEST_SHA256, WEEKDAY_CSV_ROOT_SHA256, WEEKDAY_CSV_RECEIPT,
    ONE_REQUEST_MANIFEST_SHA256, ONE_REQUEST_ROOT_SHA256, ONE_REQUEST_RECEIPT, _type,
    DEC14_NAV_MANIFEST_SHA256, DEC14_NAV_ROOT_SHA256, DEC14_NAV_CSS_SHA256,
    NOV23_WEEKDAY_MANIFEST_SHA256, NOV23_WEEKDAY_ROOT_SHA256, NOV23_WEEKDAY_CSS_SHA256,
    NOV23_WEEKDAY_RECEIPT, NOV23_WEEKDAY_ROUTE, NOV23_WEEKDAY_CSV_ROUTE,
)

from tools.verify_m1_public_release import verify_archive

BASE = "https://drevendev.github.io/Dayflare/"
DEC14_CANDIDATE = '906fc915646ad66eff2c05e46ef01ef2ee29e95d40d72a4d90dc7d5e0c23ce81'
DEC14_ARCHIVE_MANIFEST_SHA256 = '027c0c8ca3235ecc77a54ee9be482c50ac2a70b7cfcb210ffdbc40fa83470751'
DEC14_ARCHIVE_HTML_SHA256 = '297688ba0c1efc01b08eb1e42ed139a1ca38604eee1671e87a1fb1a11d682b35'
DEC14_ARCHIVE_ROUTE = f'm1/archives/{DEC14_CANDIDATE}/index.html'
OUT = Path(__file__).resolve().parents[1] / "artifacts/public-pages"


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def latest_journey(browser, address, width, *, nov29=False):
    """Replay the selected exact dated chart/filter/share lane over public HTTPS."""
    pin = LATEST_ROUTE_PINS[LATEST_ATLAS]
    dataset = '49d9d1e546c7f269493b194eb86fc4bcdd04703f66a871ac48d03275a4fc38de'
    # Exact Nov 28 release acceptance vector; do not reuse Nov 26 rows.
    rows = {"detail-en-wikipedia-6644":[[3664,3462,3219,3316,5633],4488,2317],"detail-en-wikipedia-23579":[[3596,3468,3383,3375,3073],-705,-302],"detail-en-wikipedia-48193":[[4137,3550,3806,3688,3782],70,94],"detail-en-wikipedia-333987":[[9092,8129,8855,8108,8667],350,559],"detail-en-wikipedia-7239234":[[2409,2200,2964,2513,2275],-372,-238],"detail-ru-wikipedia-7817":[[800,927,865,893,778],-202,-115],"detail-ru-wikipedia-36225":[[9193,6321,5094,4971,5550],-315,579],"detail-ru-wikipedia-83471":[[507,473,443,438,485],54,47],"detail-ru-wikipedia-149670":[[561,511,543,496,610],166,114],"detail-ru-wikipedia-1016844":[[229,229,274,239,273],78,34]}
    opposite = 'detail-ru-wikipedia-36225'
    route, entry_id, prefix = LATEST_ATLAS, '#open-additional-nov28', 'latest'
    if nov29:
        route, entry_id, prefix = NOV29_ROUTE, '#open-additional-nov29', 'nov29'
        pin, dataset = NOV29_SHA256, NOV29_RECEIPT['candidate_sha256']
        rows = {"detail-en-wikipedia-6644":[[3876,3295,3221,3348,5745],4847,2397],"detail-en-wikipedia-23579":[[3636,3372,3403,3342,3151],-473,-191],"detail-en-wikipedia-48193":[[4020,3602,3787,3721,3748],-12,27],"detail-en-wikipedia-333987":[[9023,8222,8970,7939,8942],692,1003],"detail-en-wikipedia-7239234":[[2361,2203,2976,2539,2252],-396,-287],"detail-ru-wikipedia-7817":[[807,921,903,873,762],-252,-111],"detail-ru-wikipedia-36225":[[6973,5944,5053,4947,5804],611,857],"detail-ru-wikipedia-83471":[[508,463,445,431,521],134,90],"detail-ru-wikipedia-149670":[[562,496,550,494,625],204,131],"detail-ru-wikipedia-1016844":[[213,232,280,252,252],20,0]}
        opposite = 'detail-en-wikipedia-48193'
    left, right = 'detail-en-wikipedia-6644', 'detail-en-wikipedia-23579'
    shots = []

    def capture(page, name, locator):
        locator.scroll_into_view_if_needed()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        path = OUT / f'{prefix}-{width}-{name}.png'
        page.screenshot(path=str(path))
        shots.append({'file': path.name, 'sha256': sha256(path.read_bytes()).hexdigest()})

    with browser.new_context(viewport={'width': width, 'height': 844},
                             reduced_motion='reduce', service_workers='block',
                             accept_downloads=True) as context:
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))

        def visit(url):
            response = page.goto(url, wait_until='load')
            assert response and response.status == 200
            assert response.headers['content-type'].startswith('text/html')
            assert sha256(response.body()).hexdigest() == pin

        def visible(selector):
            return set(page.locator(selector).evaluate_all('els => els.map(e => e.dataset.series)'))

        assert page.goto(address, wait_until='load').status == 200
        entry = page.locator(entry_id)
        expect(entry).to_be_visible()
        assert entry.get_attribute('href') == route
        if nov29:
            assert entry.evaluate('el => el.parentElement.firstElementChild === el && el.scrollWidth <= el.clientWidth')
            assert '26 Oct–29 Nov 2026 UTC' in entry.inner_text()
        assert entry.bounding_box()['height'] >= 44
        assert '350 daily counts' in entry.inner_text() and 'not live' in entry.inner_text()
        entry.focus()
        page.keyboard.press('Shift+Tab')
        page.keyboard.press('Tab')
        expect(entry).to_be_focused()
        assert entry.evaluate('e => e.matches(":focus-visible") && parseFloat(getComputedStyle(e).outlineWidth) >= 2')
        capture(page, 'entry', entry)
        with page.expect_navigation(wait_until='load') as nav:
            page.keyboard.press('Enter')
        assert nav.value.status == 200 and page.url == urljoin(address, route)
        assert nav.value.headers['content-type'].startswith('text/html')
        assert sha256(nav.value.body()).hexdigest() == pin
        expect(page.locator('.warning')).to_contain_text('not a live feed')
        assert visible('.card:not([hidden])') == set(rows)
        expect(page.locator('article .scroll tbody tr')).to_have_count(350)
        actual = page.locator('.card').evaluate_all('es => es.map(e => ({...e.dataset}))')
        assert {x['series']: (int(x['delta2']), int(x['weekStep'])) for x in actual} == {
            k: (d, s) for k, (_, d, s) in rows.items()}
        detail = page.locator('#detail-en-wikipedia-6644')
        if nov29:
            expect(page.locator('.warning')).to_contain_text('UPSTREAM ORIGIN NOT INDEPENDENTLY VERIFIED')
            for value in ('5,745', '3,321.5', '+2,423.5'):
                expect(detail.locator('.metrics')).to_contain_text(value)
            daily = detail.locator('#day-detail-en-wikipedia-6644-2026-11-29')
            expect(daily.locator('td')).to_have_text('590')
            capture(page, 'exact-day', daily)
        else:
            expect(detail.locator('.metrics')).to_contain_text('5,633')
            expect(detail.locator('.metrics')).to_contain_text('+2,244')
        capture(page, 'curling', detail.locator('.daily-curve'))
        page.locator('#atlas-query').fill('no-matching-additional-test-123')
        expect(page.locator('#atlas-empty')).to_be_visible()
        capture(page, 'empty', page.locator('#atlas-empty'))
        page.locator('#atlas-filters button[type=reset]').click()
        selector = page.locator('#atlas-step-direction')
        selector.focus()
        selector.press('End')
        expect(selector).to_have_value('opposite')
        assert visible('.card:not([hidden])') == visible('#compare-table tbody tr:not([hidden])') == {opposite}
        capture(page, 'opposite', selector)
        with page.expect_download() as download:
            page.locator('#compare-week-changes-csv').click()
        raw = download.value.path().read_bytes()
        exported = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
        assert len(exported) == 5 and {r['snapshot_series_key'] for r in exported} == {opposite}
        assert [int(r['weekly_requests']) for r in exported] == rows[opposite][0]
        assert all(r['dataset_sha256'] == dataset for r in exported)
        shared = urljoin(page.url, page.locator('#atlas-filter-link').get_attribute('href'))
        assert parse_qs(urlsplit(shared).query)['af_step'] == ['opposite']
        assert urlsplit(shared).path == '/Dayflare/' + route
        visit(shared)
        assert visible('.card:not([hidden])') == {opposite}
        page.locator('#atlas-filters button[type=reset]').click()
        page.locator('#pair-left').select_option(left)
        page.locator('#pair-right').select_option(right)

        def pair():
            table = page.locator('#pair-table tbody tr')
            expect(table).to_have_count(2)
            for i, key in enumerate((left, right)):
                assert table.nth(i).get_attribute('data-series') == key
                assert [int(s.replace(',', '')) for s in table.nth(i).locator('td').all_inner_texts()[:5]] == rows[key][0]
            expect(page.locator('#pair-changes-table tbody tr')).to_have_count(5)
            expect(page.locator('#pair-daily-charts svg')).to_have_count(2)

        pair()
        capture(page, 'pair', page.locator('#pair-output'))
        shared = urljoin(page.url, page.locator('#pair-share').get_attribute('href'))
        assert parse_qs(urlsplit(shared).query)['af_dataset'] == [dataset]
        assert urlsplit(shared).path == '/Dayflare/' + route
        visit(shared)
        pair()
        visit(shared.replace(dataset, '0' * 64))
        expect(page.locator('#pair-output')).to_be_hidden()
        assert not errors, errors

    if nov29:
        return {'width': width, 'route': route, 'screenshots': shots,
                'csv_sha256': sha256(raw).hexdigest()}

    # The diagnostic works without JavaScript and links to the immutable atlas.
    with browser.new_context(viewport={'width': width, 'height': 844},
                             reduced_motion='reduce', java_script_enabled=False,
                             service_workers='block') as context:
        page = context.new_page()
        assert page.goto(address, wait_until='load').status == 200
        entry = page.locator('#open-weekday-10')
        assert entry.is_visible() and entry.get_attribute('href') == LATEST_DIAGNOSTIC
        assert entry.bounding_box()['height'] >= 44
        assert '3 of 10' in entry.inner_text() and '2 of 10' in entry.inner_text()
        entry.focus()
        page.keyboard.press('Shift+Tab')
        page.keyboard.press('Tab')
        assert entry.evaluate('e => e.matches(":focus-visible") && parseFloat(getComputedStyle(e).outlineWidth) >= 2')
        capture(page, 'weekday-entry', entry)
        with page.expect_navigation(wait_until='load') as nav:
            page.keyboard.press('Enter')
        assert nav.value.status == 200 and page.url == urljoin(address, LATEST_DIAGNOSTIC)
        assert nav.value.headers['content-type'].startswith('text/html')
        assert sha256(nav.value.body()).hexdigest() == LATEST_ROUTE_PINS[LATEST_DIAGNOSTIC]
        assert page.locator('main > section').count() == 10
        assert page.locator('tbody tr').count() == 70
        capture(page, 'weekday-report', page.locator('main h1'))
        links = page.locator('section a').evaluate_all('es => es.map(e => e.href)')
        assert len(links) == len(set(links)) == 10
        assert {urlsplit(link).fragment for link in links} == set(rows)
        assert all(link == urljoin(address, LATEST_ATLAS) + '#' + urlsplit(link).fragment
                   for link in links)
        # Exercise a genuine report-to-history click, with all targets verified
        # against the same immutable returned atlas bytes.
        link = page.locator('section a').first
        destination = link.get_attribute('href')
        with page.expect_navigation(wait_until='load') as nav:
            link.click()
        assert nav.value.status == 200 and sha256(nav.value.body()).hexdigest() == pin
        assert page.url == destination
        for key in rows:
            assert page.locator('#' + key).count() == 1
        capture(page, 'weekday-history', page.locator('#' + urlsplit(destination).fragment))
    return {'width': width, 'screenshots': shots, 'csv_sha256': sha256(raw).hexdigest()}


def compact_archive_journey(browser, address, width, *, edition_share=False, signal=False, dec1_weekday=False, dec03=False, dec03_weekday=False, weekday_csv=False, weekday_csv_root_sha256=WEEKDAY_CSV_ROOT_SHA256):
    """Check the actual served compact layout, including the browser-loaded CSS."""
    routes = [
        NOV29_ROUTE, LATEST_ATLAS, 'dayflare-10-2026-11-26.html',
        V2_ROUTE, 'dayflare-10-2026-11-24.html', NICHE_ROUTE,
    ]
    root_pin = SIGNAL_ROOT_SHA256 if signal else (EDITION_SHARE_ROOT_SHA256 if edition_share else COMPACT_ROOT_SHA256)
    css_pin = SIGNAL_CSS_SHA256 if signal else (EDITION_SHARE_CSS_SHA256 if edition_share else COMPACT_CSS_SHA256)
    if dec1_weekday:
        root_pin, css_pin = DEC1_WEEKDAY_ROOT_SHA256, DEC1_WEEKDAY_CSS_SHA256
    if dec03:
        root_pin, css_pin = DEC03_ROOT_SHA256, DEC03_CSS_SHA256
    if dec03_weekday:
        root_pin, css_pin = DEC03_WEEKDAY_ROOT_SHA256, DEC03_WEEKDAY_CSS_SHA256
    if weekday_csv:
        root_pin = weekday_csv_root_sha256
    if root_pin == NOV23_WEEKDAY_ROOT_SHA256:
        css_pin = NOV23_WEEKDAY_CSS_SHA256
    elif root_pin == DEC14_NAV_ROOT_SHA256:
        css_pin = DEC14_NAV_CSS_SHA256
    height = {320: 700, 390: 844, 1280: 850}[width]
    with browser.new_context(viewport={'width': width, 'height': height},
                             java_script_enabled=False, reduced_motion='reduce',
                             service_workers='block') as context:
        page = context.new_page()
        css_url = urljoin(address, 'styles.css')
        with page.expect_response(lambda response: response.url == css_url) as css:
            response = page.goto(address, wait_until='load')
        assert response and response.status == 200 and response.url == address
        assert response.headers['content-type'].startswith('text/html')
        assert sha256(response.body()).hexdigest() == root_pin
        assert css.value.status == 200
        assert css.value.headers['content-type'].startswith('text/css')
        assert sha256(css.value.body()).hexdigest() == css_pin
        links = page.locator('#dated-niche-entry > a.hero-explore')
        assert links.count() == 6
        assert [a.get_attribute('href') for a in links.all()] == routes
        assert all(a.is_visible() and 'not live' in a.inner_text() for a in links.all())
        # Same actual-root comparison as the independently accepted #397 gate.
        # Delete only the compact rule temporarily, then restore before interaction.
        sizes = page.evaluate("""() => {
            const group = document.querySelector('#dated-niche-entry');
            const sheet = [...document.styleSheets].find(s => s.href && s.href.endsWith('/styles.css'));
            const marker = '#dated-niche-entry > a.hero-explore:not(#open-additional-nov29)';
            const matches = [...sheet.cssRules].map((r,i) => [r,i]).filter(([r]) =>
                r.conditionText && r.cssText.includes(marker));
            if (matches.length !== 1) throw Error('missing/ambiguous compact CSS rule');
            const [rule,index] = matches[0], saved = rule.cssText;
            const current = group.getBoundingClientRect().height;
            const first = group.firstElementChild.getBoundingClientRect().height;
            sheet.deleteRule(index);
            const previous = group.getBoundingClientRect().height;
            const previousFirst = group.firstElementChild.getBoundingClientRect().height;
            sheet.insertRule(saved,index);
            return {current,previous,first,previousFirst};
        }""")
        assert abs(sizes['first'] - sizes['previousFirst']) < 1, sizes
        if width <= 580:
            assert sizes['previous'] - sizes['current'] >= 60, (width, sizes)
        else:
            assert abs(sizes['previous'] - sizes['current']) < 1, sizes
        assert page.evaluate('document.documentElement.scrollWidth') <= width
        links.first.focus()
        for i, link in enumerate(links.all()):
            if i:
                page.keyboard.press('Tab')
            assert link.evaluate("el => el === document.activeElement && el.matches(':focus-visible')")
            assert link.evaluate("""el => {
                const r=el.getBoundingClientRect(), s=getComputedStyle(el);
                return r.height>=44 && r.width>=44 && r.left>=0 && r.right<=innerWidth &&
                       el.scrollWidth<=el.clientWidth && s.outlineStyle!=='none' &&
                       parseFloat(s.outlineWidth)>=2;
            }""")
        group = page.locator('#dated-niche-entry')
        group.scroll_into_view_if_needed()
        path = OUT / f'compact-archive-{width}.png'
        group.screenshot(path=str(path))
        assert page.locator('#source-feedback').get_attribute('href') == 'https://github.com/drevendev/Dayflare'
        with page.expect_navigation(wait_until='load') as nav:
            page.keyboard.press('Enter')
        assert nav.value and nav.value.status == 200 and page.url == urljoin(address, NICHE_ROUTE)
        assert nav.value.headers['content-type'].startswith('text/html')
        assert sha256(nav.value.body()).hexdigest() == NICHE_SHA256
        return {'width': width, 'height': height, 'sizes': sizes, 'routes': routes,
                'root_sha256': root_pin, 'css_sha256': css_pin,
                'screenshots': [{'file': path.name, 'sha256': sha256(path.read_bytes()).hexdigest()}]}


def edition_share_journey(browser, address, width, *, signal=False, dec1_weekday=False, dec03=False, dec03_weekday=False, weekday_csv=False, weekday_csv_root_sha256=WEEKDAY_CSV_ROOT_SHA256):
    """Actual anonymous root -> report -> exact title histories, without JS."""
    expected = [
        ('en', '333987', [
            ('9,023', '1,331,343,547', '6.7774'),
            ('8,222', '1,346,054,603', '6.1082'),
            ('8,970', '1,343,281,978', '6.6777'),
            ('7,939', '1,281,915,052', '6.1931'),
            ('8,942', '1,255,704,842', '7.1211'),
        ]),
        ('ru', '36225', [
            ('6,973', '119,186,537', '58.5049'),
            ('5,944', '120,188,256', '49.4557'),
            ('5,053', '116,948,420', '43.2071'),
            ('4,947', '112,844,588', '43.8391'),
            ('5,804', '111,859,051', '51.8867'),
        ]),
    ]
    weeks = [
        '2026-10-26 to 2026-11-01', '2026-11-02 to 2026-11-08',
        '2026-11-09 to 2026-11-15', '2026-11-16 to 2026-11-22',
        '2026-11-23 to 2026-11-29',
    ]
    report_url = urljoin(address, EDITION_SHARE_ROUTE)
    height = {320: 700, 390: 844, 1280: 850}[width]
    shots = []

    def capture(page, name, locator):
        locator.scroll_into_view_if_needed()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        path = OUT / f'edition-share-{width}-{name}.png'
        page.screenshot(path=str(path))
        shots.append({'file': path.name, 'sha256': sha256(path.read_bytes()).hexdigest()})

    def check_response(response, digest):
        assert response and response.status == 200
        assert response.headers['content-type'].startswith('text/html')
        assert sha256(response.body()).hexdigest() == digest

    with browser.new_context(viewport={'width': width, 'height': height},
                             java_script_enabled=False, reduced_motion='reduce',
                             service_workers='block') as context:
        page = context.new_page()
        check_response(page.goto(address, wait_until='load'), weekday_csv_root_sha256 if weekday_csv else DEC03_WEEKDAY_ROOT_SHA256 if dec03_weekday else DEC03_ROOT_SHA256 if dec03 else (DEC1_WEEKDAY_ROOT_SHA256 if dec1_weekday else (SIGNAL_ROOT_SHA256 if signal else EDITION_SHARE_ROOT_SHA256)))
        entry = page.locator('#open-edition-share')
        assert entry.count() == 1 and entry.is_visible()
        assert entry.get_attribute('href') == EDITION_SHARE_ROUTE
        assert 'historical, not live' in entry.inner_text()
        assert entry.bounding_box()['height'] >= 44
        entry.focus()
        page.keyboard.press('Shift+Tab')
        page.keyboard.press('Tab')
        assert entry.evaluate('e => e === document.activeElement && e.matches(":focus-visible") && parseFloat(getComputedStyle(e).outlineWidth) >= 2')
        capture(page, 'entry', entry)
        with page.expect_navigation(wait_until='load') as nav:
            page.keyboard.press('Enter')
        check_response(nav.value, EDITION_SHARE_SHA256)
        assert page.url == report_url
        assert page.locator('main h1').inner_text() == 'Compare Wikipedia attention by edition'
        summary = page.locator('.latest-summary')
        assert '8,942 title views · 7.1211 per million' in summary.inner_text()
        assert '5,804 title views · 51.8867 per million' in summary.inner_text()
        capture(page, 'summary', summary)
        assert page.locator('main section').count() == 2
        for index, (edition, page_id, values) in enumerate(expected):
            section = page.locator('main section').nth(index)
            assert section.locator('h2 span').get_attribute('lang') == edition
            assert section.locator('tbody th').all_inner_texts() == weeks
            rows = section.locator('tbody tr')
            assert rows.count() == 5
            for row, exact in zip(rows.all(), values):
                cells = row.locator('.metric-value')
                assert cells.all_inner_texts() == list(exact)
                assert cells.evaluate_all("""es => es.every(e => {
                    const r=e.getBoundingClientRect(), range=document.createRange();
                    range.selectNodeContents(e);
                    const rects=[...range.getClientRects()];
                    return rects.length===1 && r.left>=0 && r.right<=innerWidth &&
                           rects[0].right<=r.right+1 && rects[0].left>=r.left-1;
                })""")
            capture(page, edition + '-table', rows.last)
            detail = 'detail-' + edition + '-wikipedia-' + page_id
            target = urljoin(address, NOV29_ROUTE) + '#' + detail
            link = section.get_by_role('link', name='Exact title history')
            assert link.get_attribute('href') == target
            link.focus()
            page.keyboard.press('Shift+Tab')
            page.keyboard.press('Tab')
            assert link.evaluate('e => e === document.activeElement && e.matches(":focus-visible")')
            with page.expect_navigation(wait_until='load') as nav:
                page.keyboard.press('Enter')
            check_response(nav.value, NOV29_SHA256)
            assert page.url == target and page.locator('#' + detail).count() == 1
            capture(page, edition + '-history', page.locator('#' + detail))
            if index == 0:
                check_response(page.goto(report_url, wait_until='load'), EDITION_SHARE_SHA256)
    return {'width': width, 'height': height, 'weekly_rows': 10, 'exact_values': 30,
            'history_links': 2, 'report_sha256': EDITION_SHARE_SHA256, 'screenshots': shots}


def signal_journey(browser, address, width, *, dec1_weekday=False, dec03=False, dec03_weekday=False, weekday_csv=False, weekday_csv_root_sha256=WEEKDAY_CSV_ROOT_SHA256):
    """Replay the accepted #406 specialist journey over actual anonymous HTTPS."""
    route = 'dayflare-10-2026-12-01-signal.html'
    pin = '6d93986a15cfed35e3f4e22d0a2903a869e2b4f3d06734d6c884bac16c873ce1'
    dataset = '9541891b7f2146affe2e6d72866b68d17fde3f2c165c29f4b037a8e3d6ea7544'
    rows = {"detail-en-wikipedia-4444":[[3464,3283,4278,2979,2997],-753,18],"detail-en-wikipedia-7021":[[490,569,608,561,917],704,356],"detail-en-wikipedia-316480":[[431,446,479,484,474],23,-10],"detail-en-wikipedia-506291":[[790,894,971,734,778],-128,44],"detail-en-wikipedia-758512":[[810,728,800,809,726],-157,-83],"detail-ru-wikipedia-125662":[[760,812,940,828,760],-120,-68],"detail-ru-wikipedia-267579":[[72,80,75,68,52],-43,-16],"detail-ru-wikipedia-1809884":[[128,99,118,121,112],-15,-9],"detail-ru-wikipedia-2019476":[[92,32,62,52,48],-18,-4],"detail-ru-wikipedia-2214990":[[56,49,55,62,73],35,11]}
    matches = {k for k, (_, d, s) in rows.items() if d*s < 0}
    assert matches == {'detail-en-wikipedia-316480','detail-en-wikipedia-4444','detail-en-wikipedia-506291'}
    left, right = 'detail-en-wikipedia-4444', 'detail-ru-wikipedia-125662'
    height = {320: 700, 390: 844, 1280: 850}[width]
    with browser.new_context(viewport={'width':width,'height':height}, reduced_motion='reduce', service_workers='block', accept_downloads=True) as context:
        page = context.new_page(); errors = []; shots = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        def capture(name, locator):
            expect(locator).to_be_visible()
            locator.scroll_into_view_if_needed()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            path = OUT/f'signal-atlas-{width}-{name}.png'
            locator.screenshot(path=str(path))
            shots.append({'file':path.name,'sha256':sha256(path.read_bytes()).hexdigest()})
        def visit(url):
            response=page.goto(url,wait_until='load')
            assert response and response.status==200 and response.headers['content-type'].startswith('text/html')
            assert sha256(response.body()).hexdigest()==pin
        def visible(selector):
            return set(page.locator(selector).evaluate_all('els => els.map(e => e.dataset.series)'))
        def reset():
            page.locator('#atlas-filters button[type=reset]').click()
            expect(page.locator('#atlas-query')).to_have_value('')
            expect(page.locator('#atlas-edition')).to_have_value('all')
            expect(page.locator('#atlas-step-direction')).to_have_value('all')
            expect(page.locator('.card:not([hidden])')).to_have_count(10)
            expect(page.locator('#compare-table tbody tr:not([hidden])')).to_have_count(10)
            assert visible('.card:not([hidden])')==visible('#compare-table tbody tr:not([hidden])')==set(rows)
        response=page.goto(address,wait_until='load'); assert response and response.status==200 and response.url==address
        assert response.headers['content-type'].startswith('text/html') and sha256(response.body()).hexdigest()==(weekday_csv_root_sha256 if weekday_csv else DEC03_WEEKDAY_ROOT_SHA256 if dec03_weekday else DEC03_ROOT_SHA256 if dec03 else (DEC1_WEEKDAY_ROOT_SHA256 if dec1_weekday else SIGNAL_ROOT_SHA256))
        entry=page.locator('#open-signal-atlas'); expect(entry).to_have_count(1)
        assert entry.get_attribute('href')==route and '28 Oct–1 Dec 2026 UTC' in entry.inner_text()
        assert '350 daily counts' in entry.inner_text() and 'different selection' in entry.inner_text()
        entry.focus(); page.keyboard.press('Shift+Tab'); page.keyboard.press('Tab'); expect(entry).to_be_focused()
        layout=entry.evaluate("""el => {
            const r=el.getBoundingClientRect(),s=getComputedStyle(el),next=document.querySelector('#dated-niche-entry').getBoundingClientRect();
            return {focus:el.matches(':focus-visible'),outline:s.outlineStyle,outlineWidth:parseFloat(s.outlineWidth),height:r.height,width:r.width,left:r.left,right:r.right,rects:el.getClientRects().length,display:s.display,direction:s.flexDirection,after:next.top-r.bottom,overflow:el.scrollWidth>el.clientWidth};
        }""")
        assert layout['focus'] and layout['outline']!='none' and layout['outlineWidth']>=2
        assert layout['height']>=44 and layout['width']>=44 and layout['left']>=0 and layout['right']<=width and layout['rects']==1 and not layout['overflow']
        assert layout['display'] in ('flex','inline-flex') and layout['direction']=='column' and layout['after']>=8
        capture('entry',page.locator('#signal-atlas-entry'))
        with page.expect_navigation(wait_until='load') as nav: page.keyboard.press('Enter')
        assert nav.value.status==200 and nav.value.headers['content-type'].startswith('text/html')
        assert sha256(nav.value.body()).hexdigest()==pin and page.url==urljoin(address,route)
        warning=page.locator('.warning')
        expect(warning).to_contain_text('HISTORICAL SNAPSHOT'); expect(warning).to_contain_text('UPSTREAM ORIGIN NOT INDEPENDENTLY VERIFIED'); expect(warning).to_contain_text('not a live feed')
        assert visible('.card:not([hidden])')==set(rows)
        expect(page.locator('article .scroll tbody tr')).to_have_count(350)
        actual=page.locator('.card').evaluate_all('es => es.map(e => ({...e.dataset}))')
        assert {x['series']:(int(x['delta2']),int(x['weekStep'])) for x in actual}=={k:(d,s) for k,(_,d,s) in rows.items()}
        capture('overview',warning)
        page.locator('#atlas-query').fill('no-matching-signal-test-123')
        expect(page.locator('#atlas-empty')).to_be_visible()
        expect(page.locator('.card:not([hidden])')).to_have_count(0)
        capture('empty',page.locator('#atlas-empty'))
        reset()
        page.locator('#atlas-edition').select_option('ru.wikipedia')
        expect(page.locator('.card:not([hidden])')).to_have_count(5)
        assert visible('.card:not([hidden])')=={k for k in rows if k.startswith('detail-ru-')}
        reset()
        selector=page.locator('#atlas-step-direction'); selector.focus(); selector.press('End')
        expect(selector).to_have_value('opposite'); expect(selector).to_be_focused()
        assert visible('.card:not([hidden])')==visible('#compare-table tbody tr:not([hidden])')==matches
        capture('opposite',selector)
        with page.expect_download() as download: page.locator('#compare-week-changes-csv').click()
        exported=list(csv.DictReader(io.StringIO(download.value.path().read_bytes().decode('utf-8-sig'))))
        assert len(exported)==15 and {r['snapshot_series_key'] for r in exported}==matches
        for key in matches: assert [int(r['weekly_requests']) for r in exported if r['snapshot_series_key']==key]==rows[key][0]
        assert all(r['dataset_sha256']==dataset for r in exported)
        shared=urljoin(page.url,page.locator('#atlas-filter-link').get_attribute('href'))
        assert parse_qs(urlsplit(shared).query)['af_step']==['opposite']
        visit(shared); assert visible('.card:not([hidden])')==matches
        reset()
        page.locator('#pair-left').select_option(left); page.locator('#pair-right').select_option(right)
        def pair():
            table=page.locator('#pair-table tbody tr'); expect(table).to_have_count(2)
            for i,key in enumerate((left,right)):
                assert table.nth(i).get_attribute('data-series')==key
                assert [int(s.replace(',','')) for s in table.nth(i).locator('td').all_inner_texts()[:5]]==rows[key][0]
            expect(page.locator('#pair-changes-table tbody tr')).to_have_count(5)
            expect(page.locator('#pair-daily-charts svg')).to_have_count(2)
            expect(page.locator('#pair-status')).to_contain_text('does not establish cross-edition entity equivalence')
        pair()
        capture('pair-charts',page.locator('#pair-daily-charts'))
        with page.expect_download() as download: page.locator('#pair-daily-csv').click()
        daily=list(csv.DictReader(io.StringIO(download.value.path().read_bytes().decode('utf-8-sig'))))
        assert len(daily)==70 and {r['snapshot_series_key'] for r in daily}=={left,right}
        assert all(r['dataset_sha256']==dataset for r in daily)
        for key in (left,right):
            actual=page.locator('#'+key+' .scroll tbody tr').evaluate_all("els => els.map(e => [e.id.slice(-10), Number(e.querySelector('td').textContent.replaceAll(',',''))])")
            assert len(actual)==35
            assert [[r['utc_date'],int(r['daily_requests'])] for r in daily if r['snapshot_series_key']==key]==actual
        shared=urljoin(page.url,page.locator('#pair-share').get_attribute('href')); params=parse_qs(urlsplit(shared).query)
        assert params['af_dataset']==[dataset] and params['af_left']==[left] and params['af_right']==[right] and urlsplit(shared).path=='/Dayflare/'+route
        visit(shared); pair()
        visit(shared.replace(dataset,'0'*64)); expect(page.locator('#pair-output')).to_be_hidden()
        assert not errors,errors
        return {'width':width,'entry_layout':layout,'screenshots':shots,'pair_daily_export_rows':70,'html_sha256':pin}


def dec1_weekday_journey(browser, address, width, *, dec03=False, dec03_weekday=False, weekday_csv=False, weekday_csv_root_sha256=WEEKDAY_CSV_ROOT_SHA256):
    """Actual anonymous root -> immutable diagnostic -> exact specialist history, no JS."""
    ids = {'detail-en-wikipedia-4444', 'detail-en-wikipedia-7021',
           'detail-en-wikipedia-316480', 'detail-en-wikipedia-506291',
           'detail-en-wikipedia-758512', 'detail-ru-wikipedia-125662',
           'detail-ru-wikipedia-267579', 'detail-ru-wikipedia-1809884',
           'detail-ru-wikipedia-2019476', 'detail-ru-wikipedia-2214990'}
    days = ['Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday', 'Monday', 'Tuesday']
    shots = []
    height = {320: 700, 390: 844, 1280: 850}[width]
    with browser.new_context(viewport={'width': width, 'height': height},
                             java_script_enabled=False, reduced_motion='reduce',
                             service_workers='block') as context:
        page = context.new_page()

        def check(response, digest):
            assert response and response.status == 200
            assert response.headers['content-type'].startswith('text/html')
            assert sha256(response.body()).hexdigest() == digest

        def capture(name, locator):
            expect(locator).to_be_visible()
            locator.scroll_into_view_if_needed()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            path = OUT / f'dec1-weekday-{width}-{name}.png'
            page.screenshot(path=str(path))
            shots.append({'file': path.name, 'sha256': sha256(path.read_bytes()).hexdigest()})

        check(page.goto(address, wait_until='load'), weekday_csv_root_sha256 if weekday_csv else DEC03_WEEKDAY_ROOT_SHA256 if dec03_weekday else DEC03_ROOT_SHA256 if dec03 else DEC1_WEEKDAY_ROOT_SHA256)
        entry = page.locator('#open-weekday-dec1')
        expect(entry).to_have_count(1)
        assert entry.get_attribute('href') == DEC1_WEEKDAY_ROUTE
        for label in ('28 Oct–1 Dec 2026 UTC', '2 of 10 median', '5 of 10 prior-week'):
            expect(entry).to_contain_text(label)
        entry.focus()
        page.keyboard.press('Shift+Tab')
        page.keyboard.press('Tab')
        expect(entry).to_be_focused()
        assert entry.evaluate("""el => {
            const r=el.getBoundingClientRect(), s=getComputedStyle(el);
            return el.matches(':focus-visible') && r.height>=44 && r.width>=44 &&
                   r.left>=0 && r.right<=innerWidth && el.scrollWidth<=el.clientWidth &&
                   s.outlineStyle!=='none' && parseFloat(s.outlineWidth)>=2;
        }""")
        capture('entry', entry)
        with page.expect_navigation(wait_until='load') as nav:
            page.keyboard.press('Enter')
        check(nav.value, DEC1_WEEKDAY_SHA256)
        assert page.url == urljoin(address, DEC1_WEEKDAY_ROUTE)
        expect(page.locator('main h1')).to_have_text('Does one weekday change the direction?')
        expect(page.locator('main > p').nth(1)).to_contain_text('2/10 median directions; 5/10 adjacent-week directions change.')
        expect(page.locator('main > p').nth(2)).to_contain_text('not a confidence interval')
        sections = page.locator('main > section')
        expect(sections).to_have_count(10)
        expect(page.locator('tbody tr')).to_have_count(70)
        for section in sections.all():
            assert section.locator('tbody th').all_inner_texts() == days
            assert section.locator('tbody td').count() == 14
        capture('report', page.locator('main h1'))
        links = page.locator('main > section a')
        hrefs = links.evaluate_all('els => els.map(e => e.href)')
        assert len(hrefs) == len(set(hrefs)) == 10
        assert {urlsplit(link).fragment for link in hrefs} == ids
        assert all(link == urljoin(address, SIGNAL_ROUTE) + '#' + urlsplit(link).fragment
                   for link in hrefs)
        first = links.first
        destination = first.get_attribute('href')
        first.focus()
        expect(first).to_be_focused()
        assert first.evaluate("el => el.matches(':focus-visible') && parseFloat(getComputedStyle(el).outlineWidth)>=2")
        with page.expect_navigation(wait_until='load') as nav:
            page.keyboard.press('Enter')
        check(nav.value, SIGNAL_SHA256)
        assert page.url == destination
        for key in ids:
            expect(page.locator('#' + key)).to_have_count(1)
        capture('history', page.locator('#' + urlsplit(destination).fragment))
    return {'width': width, 'route': DEC1_WEEKDAY_ROUTE, 'html_sha256': DEC1_WEEKDAY_SHA256,
            'omissions': 70, 'history_links': 10, 'screenshots': shots}


def dec03_weekday_journey(browser, address, width, *, weekday_csv=False, weekday_csv_root_sha256=WEEKDAY_CSV_ROOT_SHA256):
    """Actual anonymous root -> immutable diagnostic -> exact same-cohort history, no JS."""
    ids = {'detail-en-wikipedia-23579', 'detail-en-wikipedia-333987',
           'detail-en-wikipedia-48193', 'detail-en-wikipedia-6644',
           'detail-en-wikipedia-7239234', 'detail-ru-wikipedia-1016844',
           'detail-ru-wikipedia-149670', 'detail-ru-wikipedia-36225',
           'detail-ru-wikipedia-7817', 'detail-ru-wikipedia-83471'}
    days = ['Friday', 'Saturday', 'Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday']
    shots = []
    height = {320: 700, 390: 844, 1280: 850}[width]
    with browser.new_context(viewport={'width': width, 'height': height},
                             java_script_enabled=False, reduced_motion='reduce',
                             service_workers='block') as context:
        page = context.new_page()

        def check(response, digest):
            assert response and response.status == 200
            assert response.headers['content-type'].startswith('text/html')
            assert sha256(response.body()).hexdigest() == digest

        def capture(name, locator):
            expect(locator).to_be_visible()
            locator.scroll_into_view_if_needed()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            path = OUT / f'dec03-weekday-{width}-{name}.png'
            page.screenshot(path=str(path))
            shots.append({'file': path.name, 'sha256': sha256(path.read_bytes()).hexdigest()})

        check(page.goto(address, wait_until='load'), weekday_csv_root_sha256 if weekday_csv else DEC03_WEEKDAY_ROOT_SHA256)
        entry = page.locator('#open-weekday-dec03')
        expect(entry).to_have_count(1)
        assert entry.get_attribute('href') == DEC03_WEEKDAY_ROUTE
        for label in ('30 Oct–3 Dec 2026 UTC', '2 of 10 median', '1 of 10 prior-week'):
            expect(entry).to_contain_text(label)
        entry.focus()
        page.keyboard.press('Shift+Tab')
        page.keyboard.press('Tab')
        expect(entry).to_be_focused()
        assert entry.evaluate("""el => {
            const r=el.getBoundingClientRect(), s=getComputedStyle(el);
            return el.matches(':focus-visible') && r.height>=44 && r.width>=44 &&
                   r.left>=0 && r.right<=innerWidth && el.scrollWidth<=el.clientWidth &&
                   s.outlineStyle!=='none' && parseFloat(s.outlineWidth)>=2;
        }""")
        capture('entry', entry)
        with page.expect_navigation(wait_until='load') as nav:
            page.keyboard.press('Enter')
        check(nav.value, DEC03_WEEKDAY_SHA256)
        assert page.url == urljoin(address, DEC03_WEEKDAY_ROUTE)
        expect(page.locator('main h1')).to_have_text('Does one weekday change the direction?')
        expect(page.locator('main > p').nth(1)).to_contain_text('2/10 median directions; 1/10 adjacent-week directions change.')
        expect(page.locator('main > p').nth(2)).to_contain_text('not a confidence interval')
        sections = page.locator('main > section')
        expect(sections).to_have_count(10)
        expect(page.locator('tbody tr')).to_have_count(70)
        for section in sections.all():
            assert section.locator('tbody th').all_inner_texts() == days
            assert section.locator('tbody td').count() == 14
        capture('report', page.locator('main h1'))
        links = page.locator('main > section a')
        hrefs = links.evaluate_all('els => els.map(e => e.href)')
        assert len(hrefs) == len(set(hrefs)) == 10
        assert {urlsplit(link).fragment for link in hrefs} == ids
        assert all(link == urljoin(address, DEC03_ROUTE) + '#' + urlsplit(link).fragment
                   for link in hrefs)
        first = links.first
        destination = first.get_attribute('href')
        first.focus()
        expect(first).to_be_focused()
        assert first.evaluate("el => el.matches(':focus-visible') && parseFloat(getComputedStyle(el).outlineWidth)>=2")
        with page.expect_navigation(wait_until='load') as nav:
            page.keyboard.press('Enter')
        check(nav.value, DEC03_SHA256)
        assert page.url == destination
        for key in ids:
            expect(page.locator('#' + key)).to_have_count(1)
        capture('history', page.locator('#' + urlsplit(destination).fragment))
    return {'width': width, 'route': DEC03_WEEKDAY_ROUTE, 'html_sha256': DEC03_WEEKDAY_SHA256,
            'omissions': 70, 'history_links': 10, 'screenshots': shots}


def nov23_weekday_journey(browser, address, width, *, root_pin=NOV23_WEEKDAY_ROOT_SHA256):
    """Actual anonymous root -> immutable diagnostic -> exact same-cohort history, no JS."""
    ids = {'detail-en-wikipedia-10011', 'detail-en-wikipedia-17880813', 'detail-en-wikipedia-21489', 'detail-en-wikipedia-262723', 'detail-en-wikipedia-34526', 'detail-en-wikipedia-488005', 'detail-en-wikipedia-52642', 'detail-en-wikipedia-63136', 'detail-en-wikipedia-703297', 'detail-en-wikipedia-72839', 'detail-ru-wikipedia-128613', 'detail-ru-wikipedia-143474', 'detail-ru-wikipedia-1822889', 'detail-ru-wikipedia-1919610', 'detail-ru-wikipedia-24522', 'detail-ru-wikipedia-280643', 'detail-ru-wikipedia-5601656', 'detail-ru-wikipedia-72002', 'detail-ru-wikipedia-787715'}
    days = ['Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday', 'Monday']
    shots = []
    height = {320: 700, 390: 844, 1280: 850}[width]
    with browser.new_context(viewport={'width': width, 'height': height},
                             java_script_enabled=False, reduced_motion='reduce',
                             service_workers='block') as context:
        page = context.new_page()

        def check(response, digest):
            assert response and response.status == 200
            assert response.headers['content-type'].startswith('text/html')
            assert sha256(response.body()).hexdigest() == digest

        def capture(name, locator):
            expect(locator).to_be_visible()
            locator.scroll_into_view_if_needed()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            path = OUT / f'nov23-weekday-{width}-{name}.png'
            page.screenshot(path=str(path))
            shots.append({'file': path.name, 'sha256': sha256(path.read_bytes()).hexdigest()})

        check(page.goto(address, wait_until='load'), root_pin)
        entry = page.locator('#open-weekday-nov23')
        expect(entry).to_have_count(1)
        assert entry.get_attribute('href') == NOV23_WEEKDAY_ROUTE
        for label in ('20 Oct–23 Nov 2026 UTC', '5 of 19 median', '10 of 19 prior-week'):
            expect(entry).to_contain_text(label)
        entry.focus()
        page.keyboard.press('Shift+Tab')
        page.keyboard.press('Tab')
        expect(entry).to_be_focused()
        assert entry.evaluate("""el => {
            const r=el.getBoundingClientRect(), s=getComputedStyle(el);
            return el.matches(':focus-visible') && r.height>=44 && r.width>=44 &&
                   r.left>=0 && r.right<=innerWidth && el.scrollWidth<=el.clientWidth &&
                   s.outlineStyle!=='none' && parseFloat(s.outlineWidth)>=2;
        }""")
        capture('entry', entry)
        with page.expect_navigation(wait_until='load') as nav:
            page.keyboard.press('Enter')
        check(nav.value, NOV23_WEEKDAY_RECEIPT['html_sha256'])
        assert page.url == urljoin(address, NOV23_WEEKDAY_ROUTE)
        expect(page.locator('main h1')).to_have_text('Does one weekday change the direction?')
        expect(page.locator('main > p').nth(1)).to_contain_text('5/19 median directions; 10/19 adjacent-week directions change.')
        expect(page.locator('main > p').nth(2)).to_contain_text('not a confidence interval')
        sections = page.locator('main > section')
        expect(sections).to_have_count(19)
        expect(page.locator('tbody tr')).to_have_count(133)
        for section in sections.all():
            assert section.locator('tbody th').all_inner_texts() == days
            assert section.locator('tbody td').count() == 14
        capture('report', page.locator('main h1'))
        links = page.locator('main > section a')
        hrefs = links.evaluate_all('els => els.map(e => e.href)')
        assert len(hrefs) == len(set(hrefs)) == 19
        assert {urlsplit(link).fragment for link in hrefs} == ids
        assert all(link == urljoin(address, NICHE_ROUTE) + '#' + urlsplit(link).fragment
                   for link in hrefs)
        first = links.first
        destination = first.get_attribute('href')
        first.focus()
        expect(first).to_be_focused()
        assert first.evaluate("el => el.matches(':focus-visible') && parseFloat(getComputedStyle(el).outlineWidth)>=2")
        with page.expect_navigation(wait_until='load') as nav:
            page.keyboard.press('Enter')
        check(nav.value, NICHE_SHA256)
        assert page.url == destination
        for key in ids:
            expect(page.locator('#' + key)).to_have_count(1)
        capture('history', page.locator('#' + urlsplit(destination).fragment))
    return {'width': width, 'route': NOV23_WEEKDAY_ROUTE, 'html_sha256': NOV23_WEEKDAY_RECEIPT['html_sha256'],
            'omissions': 133, 'history_links': 19, 'screenshots': shots}


def dec03_journey(browser, address, width, *, dec03_weekday=False, weekday_csv=False, weekday_csv_root_sha256=WEEKDAY_CSV_ROOT_SHA256):
    """Replay the exact #426 visitor lane over anonymous public HTTPS."""
    route = 'dayflare-10-2026-12-03.html'
    pin = '9fd5941e1f2d87fb45be55ecfb0a66038e1db3ba721a721a7c6047747392285c'
    dataset = 'a134455eccaed348dfcef5099d9b44505dd0a3aaea0cf00a837b6cd73b0d4f41'
    rows = {"detail-en-wikipedia-23579":[[3425,3434,3429,3084,3291],-272,207],"detail-en-wikipedia-333987":[[8750,8499,8621,8334,9221],1322,887],"detail-en-wikipedia-48193":[[3580,3755,3812,3564,3914],493,350],"detail-en-wikipedia-6644":[[3596,3384,3217,3493,5915],4953,2422],"detail-en-wikipedia-7239234":[[2226,2851,2616,2257,2280],-313,23],"detail-ru-wikipedia-1016844":[[231,264,226,280,244],-7,-36],"detail-ru-wikipedia-149670":[[546,521,502,593,645],223,52],"detail-ru-wikipedia-36225":[[6996,5336,4989,5317,6055],1457,738],"detail-ru-wikipedia-7817":[[791,959,926,783,891],65,108],"detail-ru-wikipedia-83471":[[464,465,449,411,593],273,182]}
    matches = {k for k, (_, d, s) in rows.items() if d*s < 0}
    assert matches == {'detail-en-wikipedia-23579','detail-en-wikipedia-7239234'}
    left, right = 'detail-en-wikipedia-333987', 'detail-ru-wikipedia-36225'
    with browser.new_context(viewport={'width':width,'height':844}, reduced_motion='reduce', service_workers='block', accept_downloads=True) as context:
        page = context.new_page(); errors = []; shots = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        def capture(name, locator):
            expect(locator).to_be_visible()
            locator.scroll_into_view_if_needed()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            path = OUT/f'dec03-atlas-{width}-{name}.png'
            locator.screenshot(path=str(path))
            shots.append({'file':path.name,'sha256':sha256(path.read_bytes()).hexdigest()})
        def visit(url):
            response=page.goto(url,wait_until='load')
            assert response and response.status==200 and response.headers['content-type'].startswith('text/html')
            assert sha256(response.body()).hexdigest()==pin
        def visible(selector):
            return set(page.locator(selector).evaluate_all('els => els.map(e => e.dataset.series)'))
        def reset():
            page.locator('#atlas-filters button[type=reset]').click()
            expect(page.locator('#atlas-query')).to_have_value('')
            expect(page.locator('#atlas-edition')).to_have_value('all')
            expect(page.locator('#atlas-step-direction')).to_have_value('all')
            expect(page.locator('.card:not([hidden])')).to_have_count(10)
            expect(page.locator('#compare-table tbody tr:not([hidden])')).to_have_count(10)
            assert visible('.card:not([hidden])')==visible('#compare-table tbody tr:not([hidden])')==set(rows)
        response=page.goto(address,wait_until='load'); assert response and response.status==200 and response.url==address
        assert response.headers['content-type'].startswith('text/html') and sha256(response.body()).hexdigest()==(weekday_csv_root_sha256 if weekday_csv else DEC03_WEEKDAY_ROOT_SHA256 if dec03_weekday else DEC03_ROOT_SHA256)
        entry=page.locator('#open-additional-dec03'); expect(entry).to_have_count(1)
        assert entry.get_attribute('href')==route and '30 Oct–3 Dec 2026 UTC' in entry.inner_text()
        assert '350 daily counts' in entry.inner_text() and 'same selection, later window' in entry.inner_text()
        entry.focus(); page.keyboard.press('Shift+Tab'); page.keyboard.press('Tab'); expect(entry).to_be_focused()
        layout=entry.evaluate("""el => {
            const r=el.getBoundingClientRect(),s=getComputedStyle(el),next=document.querySelector('#signal-atlas-entry').getBoundingClientRect();
            return {focus:el.matches(':focus-visible'),outline:s.outlineStyle,outlineWidth:parseFloat(s.outlineWidth),height:r.height,width:r.width,left:r.left,right:r.right,rects:el.getClientRects().length,display:s.display,direction:s.flexDirection,after:next.top-r.bottom,overflow:el.scrollWidth>el.clientWidth};
        }""")
        assert layout['focus'] and layout['outline']!='none' and layout['outlineWidth']>=2
        assert layout['height']>=44 and layout['width']>=44 and layout['left']>=0 and layout['right']<=width and layout['rects']==1 and not layout['overflow']
        assert layout['display'] in ('flex','inline-flex') and layout['direction']=='column' and layout['after']>=8
        capture('entry',page.locator('#dec03-atlas-entry'))
        with page.expect_navigation(wait_until='load') as nav: page.keyboard.press('Enter')
        assert nav.value.status==200 and nav.value.headers['content-type'].startswith('text/html')
        assert sha256(nav.value.body()).hexdigest()==pin and page.url==urljoin(address,route)
        warning=page.locator('.warning')
        expect(warning).to_contain_text('HISTORICAL SNAPSHOT'); expect(warning).to_contain_text('UPSTREAM ORIGIN NOT INDEPENDENTLY VERIFIED'); expect(warning).to_contain_text('not a live feed')
        assert visible('.card:not([hidden])')==set(rows)
        expect(page.locator('article .scroll tbody tr')).to_have_count(350)
        actual=page.locator('.card').evaluate_all('es => es.map(e => ({...e.dataset}))')
        assert {x['series']:(int(x['delta2']),int(x['weekStep'])) for x in actual}=={k:(d,s) for k,(_,d,s) in rows.items()}
        capture('overview',warning)
        page.locator('#atlas-query').fill('no-matching-dec03-test-123')
        expect(page.locator('#atlas-empty')).to_be_visible()
        expect(page.locator('.card:not([hidden])')).to_have_count(0)
        capture('empty',page.locator('#atlas-empty'))
        reset()
        page.locator('#atlas-edition').select_option('ru.wikipedia')
        expect(page.locator('.card:not([hidden])')).to_have_count(5)
        assert visible('.card:not([hidden])')=={k for k in rows if k.startswith('detail-ru-')}
        reset()
        selector=page.locator('#atlas-step-direction'); selector.focus(); selector.press('End')
        expect(selector).to_have_value('opposite'); expect(selector).to_be_focused()
        assert visible('.card:not([hidden])')==visible('#compare-table tbody tr:not([hidden])')==matches
        fit=selector.evaluate("""el => {const s=getComputedStyle(el), c=document.createElement('canvas').getContext('2d'); c.font=[s.fontStyle,s.fontWeight,s.fontSize,s.fontFamily].join(' '); return {text:el.selectedOptions[0].textContent, measured:c.measureText(el.selectedOptions[0].textContent).width, available:el.clientWidth-parseFloat(s.paddingLeft)-parseFloat(s.paddingRight)-24};}""")
        assert fit['text']=='Opposite signs' and fit['measured']<=fit['available'], fit
        capture('opposite',selector)
        with page.expect_download() as download: page.locator('#compare-week-changes-csv').click()
        exported=list(csv.DictReader(io.StringIO(download.value.path().read_bytes().decode('utf-8-sig'))))
        assert len(exported)==10 and {r['snapshot_series_key'] for r in exported}==matches
        for key in matches: assert [int(r['weekly_requests']) for r in exported if r['snapshot_series_key']==key]==rows[key][0]
        assert all(r['dataset_sha256']==dataset for r in exported)
        shared=urljoin(page.url,page.locator('#atlas-filter-link').get_attribute('href'))
        assert parse_qs(urlsplit(shared).query)['af_step']==['opposite']
        visit(shared); assert visible('.card:not([hidden])')==matches
        reset()
        page.locator('#pair-left').select_option(left); page.locator('#pair-right').select_option(right)
        def pair():
            table=page.locator('#pair-table tbody tr'); expect(table).to_have_count(2)
            for i,key in enumerate((left,right)):
                assert table.nth(i).get_attribute('data-series')==key
                assert [int(s.replace(',','')) for s in table.nth(i).locator('td').all_inner_texts()[:5]]==rows[key][0]
            expect(page.locator('#pair-changes-table tbody tr')).to_have_count(5)
            expect(page.locator('#pair-daily-charts svg')).to_have_count(2)
            expect(page.locator('#pair-status')).to_contain_text('does not establish cross-edition entity equivalence')
        pair()
        capture('pair-charts',page.locator('#pair-daily-charts'))
        with page.expect_download() as download: page.locator('#pair-daily-csv').click()
        daily=list(csv.DictReader(io.StringIO(download.value.path().read_bytes().decode('utf-8-sig'))))
        assert len(daily)==70 and {r['snapshot_series_key'] for r in daily}=={left,right}
        assert all(r['dataset_sha256']==dataset for r in daily)
        for key in (left,right):
            actual=page.locator('#'+key+' .scroll tbody tr').evaluate_all("els => els.map(e => [e.id.slice(-10), Number(e.querySelector('td').textContent.replaceAll(',',''))])")
            assert len(actual)==35
            assert [[r['utc_date'],int(r['daily_requests'])] for r in daily if r['snapshot_series_key']==key]==actual
        shared=urljoin(page.url,page.locator('#pair-share').get_attribute('href')); params=parse_qs(urlsplit(shared).query)
        assert params['af_dataset']==[dataset] and params['af_left']==[left] and params['af_right']==[right] and urlsplit(shared).path=='/Dayflare/'+route
        visit(shared); pair()
        visit(shared.replace(dataset,'0'*64)); expect(page.locator('#pair-output')).to_be_hidden()
        assert not errors,errors
        return {'width':width,'entry_layout':layout,'fit':fit,'screenshots':shots,'pair_daily_export_rows':70,'html_sha256':pin}


def weekday_csv_journey(browser, address, width, *, weekday_csv_root_sha256=WEEKDAY_CSV_ROOT_SHA256):
    """Anonymous no-JS keyboard downloads from the exact published landing."""
    height = {320: 700, 390: 844, 1280: 850}[width]
    panels = {p['panel']: p for p in WEEKDAY_CSV_RECEIPT['panels']}
    nov23 = weekday_csv_root_sha256 in (NOV23_WEEKDAY_ROOT_SHA256, DEC14_NAV_ROOT_SHA256)
    if nov23:
        p = NOV23_WEEKDAY_RECEIPT
        panels['nov23-niche'] = dict(route=p['csv_route'], sha256=p['csv_sha256'],
                                    source_html=p['atlas_route'], source_html_sha256=p['source_html_sha256'],
                                    observation_window_utc=p['observation_window_utc'], rows=p['csv_rows'])
    downloads = []
    with browser.new_context(viewport={'width': width, 'height': height},
                             java_script_enabled=False, reduced_motion='reduce',
                             service_workers='block', accept_downloads=True) as context:
        page = context.new_page()
        response = page.goto(address, wait_until='load')
        assert response and response.status == 200 and response.url == address
        assert response.headers['content-type'].startswith('text/html')
        assert sha256(response.body()).hexdigest() == weekday_csv_root_sha256
        group = page.locator('#weekday-csv-downloads')
        links = group.locator('a[download]')
        ordered = ('dec03', 'dec1-signal', 'nov23-niche', 'nov28') if nov23 else ('dec03', 'dec1-signal', 'nov28')
        expect(links).to_have_count(len(ordered))
        links.first.focus()
        for index, key in enumerate(ordered):
            if index:
                page.keyboard.press('Tab')
            panel = panels[key]
            link = links.nth(index)
            assert link.get_attribute('id') == 'download-weekday-' + key
            assert link.get_attribute('href') == panel['route']
            expect(link).to_be_focused()
            assert link.evaluate("""el => {
                const r=el.getBoundingClientRect(), s=getComputedStyle(el);
                return el.matches(':focus-visible') && r.left>=0 && r.right<=innerWidth &&
                       el.scrollWidth<=el.clientWidth && s.outlineStyle!=='none' &&
                       parseFloat(s.outlineWidth)>=2;
            }""")
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            if index == 0:
                shot = OUT / f'weekday-csv-public-{width}.png'
                group.screenshot(path=str(shot))
            with page.expect_download() as downloaded:
                page.keyboard.press('Enter')
            item = downloaded.value
            assert item.url == urljoin(address, panel['route'])
            assert item.suggested_filename == panel['route']
            assert item.failure() is None
            raw = item.path().read_bytes()
            assert sha256(raw).hexdigest() == panel['sha256']
            rows = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
            histories = 19 if key == 'nov23-niche' else 10
            assert len(rows) == panel['rows'] == histories * 8
            assert len({r['title_history_id'] for r in rows}) == histories
            assert len({(r['title_history_id'], r['omitted_utc_weekday']) for r in rows}) == histories * 8
            if key == 'nov23-niche':
                assert len(raw) == 39861
                assert len({r['title_history_id'] for r in rows if r['median_direction_changed'] == '1'}) == 5
                assert len({r['title_history_id'] for r in rows if r['prior_week_direction_changed'] == '1'}) == 10
            assert all(r['method'] == WEEKDAY_CSV_RECEIPT['diagnostic_version']
                       and r['source'] == urljoin(address, panel['source_html'])
                       and r['source_html_sha256'] == panel['source_html_sha256']
                       and [r['observation_start'], r['observation_end']] == panel['observation_window_utc']
                       and r['days_per_week'] == ('7' if r['omitted_utc_weekday']=='none' else '6')
                       for r in rows)
            assert page.url == address
            downloads.append({'route': panel['route'], 'sha256': panel['sha256'],
                              'bytes': len(raw), 'rows': len(rows)})
    return {'width': width, 'downloads': downloads,
            'screenshots': [{'file': shot.name, 'sha256': sha256(shot.read_bytes()).hexdigest()}]}


def one_request_csv_journey(browser, address, width, *, root_pin=ONE_REQUEST_ROOT_SHA256):
    """Verify an anonymous, no-JS download of the exact one-request export."""
    height = {320: 700, 390: 844, 1280: 850}[width]
    pin = ONE_REQUEST_RECEIPT
    with browser.new_context(viewport={'width': width, 'height': height},
                             java_script_enabled=False, reduced_motion='reduce',
                             service_workers='block', accept_downloads=True) as context:
        page = context.new_page()
        response = page.goto(address, wait_until='load')
        assert response and response.status == 200 and response.url == address
        assert response.headers['content-type'].startswith('text/html')
        assert sha256(response.body()).hexdigest() == root_pin
        group = page.locator('#one-request-csv-download')
        link = group.locator('a[download]')
        expect(link).to_have_count(1)
        assert link.get_attribute('id') == 'download-one-request-dec1'
        assert link.get_attribute('href') == pin['route']
        assert 'Ten observed rows and 100 hypothetical' in group.inner_text()
        assert 'undefined at zero baseline' in group.inner_text()
        link.focus()
        page.keyboard.press('Shift+Tab')
        page.keyboard.press('Tab')
        expect(link).to_be_focused()
        assert link.evaluate("""el => {
            const r=el.getBoundingClientRect(), s=getComputedStyle(el);
            return el.matches(':focus-visible') && r.left>=0 && r.right<=innerWidth &&
                   el.scrollWidth<=el.clientWidth && s.outlineStyle!=='none' &&
                   parseFloat(s.outlineWidth)>=2;
        }""")
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        shot = OUT / f'one-request-csv-public-{width}.png'
        group.screenshot(path=str(shot))
        target = urljoin(address, pin['route'])
        direct = context.request.get(target, max_redirects=0, timeout=12000,
                                     headers={'Accept-Encoding': 'identity', 'Cache-Control': 'no-cache'})
        assert direct.status == 200 and direct.url == target
        mime = direct.headers.get('content-type', '')
        _type(pin['route'], mime)
        assert len(direct.body()) == 33864 and sha256(direct.body()).hexdigest() == pin['sha256']
        with page.expect_download() as downloaded:
            page.keyboard.press('Enter')
        item = downloaded.value
        assert item.url == target and item.suggested_filename == pin['route']
        assert item.failure() is None
        raw = item.path().read_bytes()
        assert raw == direct.body()
        reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
        rows = list(reader)
        assert len(reader.fieldnames) == pin['columns'] == 24
        assert len(rows) == pin['rows'] == 110
        observed = [r for r in rows if r['scenario'] == 'observed']
        hypothetical = [r for r in rows if r['scenario'] == 'hypothetical']
        ids = {r['title_history_id'] for r in observed}
        assert len(observed) == len(ids) == pin['observed_rows'] == 10
        assert len(hypothetical) == pin['hypothetical_rows'] == 100
        assert all(r['changed_utc_week'] == '' and r['request_adjustment'] == '0' for r in observed)
        assert {(r['title_history_id'], r['changed_utc_week'], r['request_adjustment'])
                for r in hypothetical} == {(i, str(w), str(d)) for i in ids
                                            for w in range(1, 6) for d in (-1, 1)}
        assert all(r['method'] == pin['diagnostic_version']
                   and r['source'] == urljoin(address, pin['source_html'])
                   and r['source_html_sha256'] == pin['source_html_sha256']
                   and [r['observation_start'], r['observation_end']] == pin['observation_window_utc']
                   for r in rows)
        assert page.url == address
    return {'width': width, 'route': pin['route'], 'sha256': pin['sha256'],
            'http_status': 200, 'content_type': mime, 'bytes': len(raw),
            'rows': len(rows), 'columns': len(reader.fieldnames),
            'observed': len(observed), 'hypothetical': len(hypothetical),
            'screenshots': [{'file': shot.name, 'sha256': sha256(shot.read_bytes()).hexdigest()}]}


def dec14_landing_journey(browser, address, width):
    """Check current primary and earlier-edition navigation without JavaScript."""
    height = {320: 700, 390: 844, 1280: 850}[width]
    shots = []
    with browser.new_context(viewport={'width': width, 'height': height},
                             java_script_enabled=False, reduced_motion='reduce',
                             service_workers='block') as context:
        page = context.new_page()
        response = page.goto(address, wait_until='load')
        assert response and response.status == 200 and response.url == address
        assert response.headers['content-type'].startswith('text/html')
        assert sha256(response.body()).hexdigest() == DEC14_NAV_ROOT_SHA256
        jumps = page.locator('#atlas-jumps a')
        assert [a.get_attribute('href') for a in jumps.all()] == [
            '#dec14-atlas-entry', '#dec03-atlas-entry',
            '#edition-share-entry', '#baseline-diagnostic-entry']
        assert page.locator('#open-weekday-dec03 strong').inner_text() == (
            '10-title atlas weekday sensitivity · 3 December')
        earlier = jumps.nth(1)
        earlier.focus()
        page.keyboard.press('Shift+Tab')
        page.keyboard.press('Tab')
        expect(earlier).to_be_focused()
        page.keyboard.press('Enter')
        page.wait_for_function("location.hash === '#dec03-atlas-entry'", timeout=3000)
        older = page.locator('#open-additional-dec03')
        expect(older).to_be_visible()
        assert older.evaluate("el => { const r=el.getBoundingClientRect(); return r.top < innerHeight && r.bottom > 0; }")
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        shot = OUT / f'dec14-earlier-{width}.png'
        older.screenshot(path=str(shot))
        shots.append({'file': shot.name, 'sha256': sha256(shot.read_bytes()).hexdigest()})
        page.goto(address, wait_until='load')
        entry = page.locator('#open-dec14-atlas')
        expect(entry).to_have_count(1)
        assert entry.get_attribute('href') == DEC14_ARCHIVE_ROUTE
        for label in ('14 December', '700 daily counts', 'historical snapshot, not live'):
            expect(entry).to_contain_text(label)
        entry.focus()
        page.keyboard.press('Shift+Tab')
        page.keyboard.press('Tab')
        expect(entry).to_be_focused()
        assert entry.evaluate("""el => {
            const r=el.getBoundingClientRect(), s=getComputedStyle(el);
            return el.matches(':focus-visible') && r.height>=44 && r.width>=44 &&
                   r.left>=0 && r.right<=innerWidth && el.scrollWidth<=el.clientWidth &&
                   s.outlineStyle!=='none' && parseFloat(s.outlineWidth)>=2;
        }""")
        shot = OUT / f'dec14-primary-{width}.png'
        entry.screenshot(path=str(shot))
        shots.append({'file': shot.name, 'sha256': sha256(shot.read_bytes()).hexdigest()})
        with page.expect_navigation(wait_until='load') as nav:
            page.keyboard.press('Enter')
        response = nav.value
        assert response and response.status == 200 and page.url == urljoin(address, DEC14_ARCHIVE_ROUTE)
        assert response.headers['content-type'].startswith('text/html')
        assert sha256(response.body()).hexdigest() == DEC14_ARCHIVE_HTML_SHA256
        expect(page.locator('.cards > .card')).to_have_count(20)
        expect(page.locator('#share-restore')).to_have_attribute('data-end', '2026-12-14')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        shot = OUT / f'dec14-reader-{width}.png'
        page.screenshot(path=str(shot))
        shots.append({'file': shot.name, 'sha256': sha256(shot.read_bytes()).hexdigest()})
    return {'width': width, 'route': DEC14_ARCHIVE_ROUTE, 'html_sha256': DEC14_ARCHIVE_HTML_SHA256,
            'screenshots': shots}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-manifest-sha256", required=True)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=False)
    dated.OUT = OUT
    receipt = {
        "status": "INCOMPLETE",
        "transport": "ANONYMOUS_PUBLIC_HTTPS",
        "url": BASE,
        "expected_manifest_sha256": args.expected_manifest_sha256,
        "started_utc": utc_now(),
        "journeys": [],
        "versioned_journeys": [],
        "latest_journeys": [],
        "nov29_journeys": [],
        "compact_archive_journeys": [],
        "edition_share_journeys": [],
        "signal_journeys": [],
        "dec1_weekday_journeys": [],
        "dec03_journeys": [],
        "dec03_weekday_journeys": [],
        "weekday_csv_journeys": [],
        "one_request_csv_journeys": [],
        "nov23_weekday_journeys": [],
        "dec14_landing_journeys": [],
    }
    dec14_nav = args.expected_manifest_sha256 == DEC14_NAV_MANIFEST_SHA256
    nov23_weekday = dec14_nav or args.expected_manifest_sha256 == NOV23_WEEKDAY_MANIFEST_SHA256
    one_request = nov23_weekday or args.expected_manifest_sha256 == ONE_REQUEST_MANIFEST_SHA256
    weekday_csv = one_request or args.expected_manifest_sha256 == WEEKDAY_CSV_MANIFEST_SHA256
    weekday_csv_root_sha256 = (DEC14_NAV_ROOT_SHA256 if dec14_nav else
                                NOV23_WEEKDAY_ROOT_SHA256 if nov23_weekday else
                                ONE_REQUEST_ROOT_SHA256 if one_request else WEEKDAY_CSV_ROOT_SHA256)
    # Dispatch all existing #432 journeys for this append-only release, but
    # keep the new exact manifest pin for both public HTTP byte verifications.
    journey_manifest = DEC03_WEEKDAY_MANIFEST_SHA256 if weekday_csv else args.expected_manifest_sha256
    dec03_weekday = journey_manifest == DEC03_WEEKDAY_MANIFEST_SHA256
    try:
        receipt["http_before"] = asdict(verify(BASE, args.expected_manifest_sha256))
        if dec14_nav:
            receipt["dec14_archive_http"] = verify_archive(
                BASE + "m1/", DEC14_ARCHIVE_MANIFEST_SHA256,
                "run-20261217-131314-a32c03ef7daa", "2026-12-14", DEC14_CANDIDATE)
        with sync_playwright() as playwright:
            browser = launch_chromium(playwright)
            try:
                for width in (320, 390, 1280):
                    receipt["journeys"].append(dated.journey(browser, BASE, width))
                    if journey_manifest in (V2_MANIFEST_SHA256, LATEST_MANIFEST_SHA256,
                                                        NOV29_MANIFEST_SHA256, COMPACT_MANIFEST_SHA256,
                                                        EDITION_SHARE_MANIFEST_SHA256, SIGNAL_MANIFEST_SHA256, DEC1_WEEKDAY_MANIFEST_SHA256, DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256):
                        receipt["versioned_journeys"].append(dated.candidate_journey(
                            browser, BASE, width, V2_SHA256, route=V2_ROUTE,
                            entry_selector="#open-niche-edition"))
                    if journey_manifest in (LATEST_MANIFEST_SHA256, NOV29_MANIFEST_SHA256,
                                                        COMPACT_MANIFEST_SHA256, EDITION_SHARE_MANIFEST_SHA256, SIGNAL_MANIFEST_SHA256, DEC1_WEEKDAY_MANIFEST_SHA256, DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256):
                        receipt["latest_journeys"].append(latest_journey(browser, BASE, width))
                    if journey_manifest in (NOV29_MANIFEST_SHA256, COMPACT_MANIFEST_SHA256,
                                                        EDITION_SHARE_MANIFEST_SHA256, SIGNAL_MANIFEST_SHA256, DEC1_WEEKDAY_MANIFEST_SHA256, DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256):
                        receipt["nov29_journeys"].append(latest_journey(browser, BASE, width, nov29=True))
                    if journey_manifest in (COMPACT_MANIFEST_SHA256, EDITION_SHARE_MANIFEST_SHA256, SIGNAL_MANIFEST_SHA256, DEC1_WEEKDAY_MANIFEST_SHA256, DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256):
                        receipt["compact_archive_journeys"].append(compact_archive_journey(
                            browser, BASE, width,
                            edition_share=journey_manifest == EDITION_SHARE_MANIFEST_SHA256,
                            signal=journey_manifest in (SIGNAL_MANIFEST_SHA256, DEC1_WEEKDAY_MANIFEST_SHA256, DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256),
                            dec1_weekday=journey_manifest in (DEC1_WEEKDAY_MANIFEST_SHA256, DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256),
                            dec03=journey_manifest in (DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256),
                            dec03_weekday=dec03_weekday, weekday_csv=weekday_csv, weekday_csv_root_sha256=weekday_csv_root_sha256))
                    if journey_manifest in (EDITION_SHARE_MANIFEST_SHA256, SIGNAL_MANIFEST_SHA256, DEC1_WEEKDAY_MANIFEST_SHA256, DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256):
                        receipt["edition_share_journeys"].append(edition_share_journey(
                            browser, BASE, width, signal=journey_manifest in (SIGNAL_MANIFEST_SHA256, DEC1_WEEKDAY_MANIFEST_SHA256, DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256),
                            dec1_weekday=journey_manifest in (DEC1_WEEKDAY_MANIFEST_SHA256, DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256),
                            dec03=journey_manifest in (DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256),
                            dec03_weekday=dec03_weekday, weekday_csv=weekday_csv, weekday_csv_root_sha256=weekday_csv_root_sha256))
                    if journey_manifest in (SIGNAL_MANIFEST_SHA256, DEC1_WEEKDAY_MANIFEST_SHA256, DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256):
                        receipt["signal_journeys"].append(signal_journey(browser, BASE, width,
                            dec1_weekday=journey_manifest in (DEC1_WEEKDAY_MANIFEST_SHA256, DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256),
                            dec03=journey_manifest in (DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256),
                            dec03_weekday=dec03_weekday, weekday_csv=weekday_csv, weekday_csv_root_sha256=weekday_csv_root_sha256))
                    if journey_manifest in (DEC1_WEEKDAY_MANIFEST_SHA256, DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256):
                        receipt["dec1_weekday_journeys"].append(dec1_weekday_journey(browser, BASE, width,
                            dec03=journey_manifest in (DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256),
                            dec03_weekday=dec03_weekday, weekday_csv=weekday_csv, weekday_csv_root_sha256=weekday_csv_root_sha256))
                    if journey_manifest in (DEC03_MANIFEST_SHA256, DEC03_WEEKDAY_MANIFEST_SHA256):
                        receipt["dec03_journeys"].append(dec03_journey(browser, BASE, width, dec03_weekday=dec03_weekday, weekday_csv=weekday_csv, weekday_csv_root_sha256=weekday_csv_root_sha256))
                    if dec03_weekday:
                        receipt["dec03_weekday_journeys"].append(dec03_weekday_journey(browser, BASE, width, weekday_csv=weekday_csv, weekday_csv_root_sha256=weekday_csv_root_sha256))
                    if weekday_csv:
                        receipt["weekday_csv_journeys"].append(weekday_csv_journey(browser, BASE, width, weekday_csv_root_sha256=weekday_csv_root_sha256))
                    if one_request:
                        receipt["one_request_csv_journeys"].append(one_request_csv_journey(browser, BASE, width, root_pin=weekday_csv_root_sha256))
                    if nov23_weekday:
                        receipt["nov23_weekday_journeys"].append(nov23_weekday_journey(
                            browser, BASE, width, root_pin=weekday_csv_root_sha256))
                    if dec14_nav:
                        receipt["dec14_landing_journeys"].append(dec14_landing_journey(browser, BASE, width))
            finally:
                browser.close()
        receipt["http_after"] = asdict(verify(BASE, args.expected_manifest_sha256))
        assert receipt["http_before"] == receipt["http_after"]
        receipt["status"] = "HTTP_AND_BROWSER_PASS_REVIEW_PENDING"
    except Exception as exc:
        receipt["status"] = "FAIL"
        receipt["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        receipt["finished_utc"] = utc_now()
        (OUT / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n",
                                          encoding="utf-8")
    print("PASS public HTTPS pinned bytes and Chromium visitor journeys; screenshot review pending")


if __name__ == "__main__":
    main()
