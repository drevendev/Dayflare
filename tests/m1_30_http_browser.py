"""Read-only real Chromium HTTP acceptance of the *unpublished* 30-title reader.

Exercises repository-retained, exact-byte data; not an M0 mock, GitHub Pages
deployment, or an external Wikimedia request.
"""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
from fractions import Fraction
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright
from browser_m0_http import server
from browser_runner import launch_chromium
from tools.m1_30_reader import render
from tools.m1_30_retained_candidate import read_candidate

WIDTHS = (320, 390, 1280)
OUT = ROOT / 'artifacts' / 'm0-http' / '30-reader'


def screenshot(page, width: int, state: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(OUT / f'{width}-{state}.png'), full_page=True)


def assert_no_horizontal_overflow(page, state: str, width: int) -> None:
    actual = page.evaluate('({viewport: innerWidth, document: document.documentElement.scrollWidth})')
    assert actual['document'] <= actual['viewport'], (width, state, actual)


def stale_dataset_url(url: str) -> str:
    parts = urlsplit(url)
    query = [(key, 'no-longer-this-dataset' if key == 'dataset' else value)
             for key, value in parse_qsl(parts.query, keep_blank_values=True)]
    return urlunsplit(parts._replace(query=urlencode(query)))


def visitor(browser, url: str, width: int, dataset: str, method: str) -> None:
    context = browser.new_context(viewport={'width': width, 'height': 840},
                                  reduced_motion='reduce', accept_downloads=True)
    errors, requests = [], []
    try:
        page = context.new_page()
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('request', lambda r: requests.append(r.url))
        response = page.goto(url, wait_until='load', timeout=18000)
        assert response and response.status == 200
        assert page.locator('h1').count() == 1
        assert page.locator('.tile').count() == 30
        assert 'OFFLINE' in page.locator('body').inner_text()
        assert page.locator('script#dataset').count() == 1
        assert page.locator('script#dataset').evaluate('(e) => JSON.parse(e.textContent).dataset') == dataset
        assert page.locator('#result-count').inner_text() == '30 of 30 histories'

        # One-click, version-bound comparison of the two measured header examples.
        pair_link = page.locator('.spotlight-pair-link')
        assert pair_link.count() == 1 and pair_link.is_visible()
        href = pair_link.get_attribute('href')
        assert href and urlsplit(href).fragment == 'compare'
        query = dict(parse_qsl(urlsplit(href).query))
        assert query['dataset'] == dataset and query['method'] == method
        assert set(query) == {'dataset', 'method', 'left', 'right'}
        assert query['left'] != query['right']
        assert page.locator('.tile[data-page-id="' + query['left'] + '"]').count() == 1
        assert page.locator('.tile[data-page-id="' + query['right'] + '"]').count() == 1
        pair_link.focus()
        assert pair_link.evaluate('(e) => document.activeElement === e')
        page.keyboard.press('Enter')
        assert page.locator('#left').input_value() == query['left']
        assert page.locator('#right').input_value() == query['right']
        assert page.locator('#invalid-link').is_hidden()
        assert page.locator('#comparison .pair-chart').count() == 1
        assert page.locator('#share-summary').is_visible()
        assert_no_horizontal_overflow(page, 'highlight-pair-compare', width)
        response = page.goto(url, wait_until='load', timeout=18000)
        assert response and response.status == 200

        # The complete weekly cohort has a first-screen, native, no-JS export.
        cohort_link = page.locator('a.cohort-csv')
        assert cohort_link.count() == 1 and cohort_link.is_visible()
        assert cohort_link.get_attribute('download') == 'dayflare-30-weekly-summary.csv'
        weekly_href = cohort_link.get_attribute('href')
        assert weekly_href and weekly_href.startswith('data:text/csv;charset=utf-8,')
        weekly_text = unquote(weekly_href.split(',', 1)[1])
        assert weekly_text.count('\r\n') == 31
        weekly_rows = list(csv.DictReader(StringIO(weekly_text)))
        assert len(weekly_rows) == 30
        assert weekly_rows[0]['project_page_id'] == page.locator('.tile').first.get_attribute('data-page-id')
        assert weekly_rows[0]['dataset_id'] == dataset and weekly_rows[0]['method_version'] == method
        assert all(r['recorded_api_endpoint'].startswith('https://wikimedia.org/')
                   and len(r['reported_response_sha256']) == 64 for r in weekly_rows)
        if width == 390:
            cohort_link.focus()
            assert cohort_link.evaluate('(e) => document.activeElement === e')
            with page.expect_download(timeout=10000) as weekly_download:
                page.keyboard.press('Enter')
        else:
            with page.expect_download(timeout=10000) as weekly_download:
                cohort_link.click()
        assert weekly_download.value.suggested_filename == 'dayflare-30-weekly-summary.csv'
        assert_no_horizontal_overflow(page, 'cohort-weekly-csv', width)

        daily_link = page.locator('a.cohort-daily')
        assert daily_link.count() == 1 and daily_link.is_visible()
        assert daily_link.get_attribute('download') == 'dayflare-30-all-daily.csv'
        daily_href = daily_link.get_attribute('href')
        assert daily_href and daily_href.startswith('data:text/csv;charset=utf-8,')
        daily_text = unquote(daily_href.split(',', 1)[1])
        assert daily_text.count('\r\n') == 1051
        daily_rows = list(csv.DictReader(StringIO(daily_text)))
        assert len(daily_rows) == 1050
        assert daily_rows[0]['project_page_id'] == page.locator('.tile').first.get_attribute('data-page-id')
        assert all(r['dataset_id'] == dataset and r['method_version'] == method
                   and len(r) == 5 for r in daily_rows)
        if width == 390:
            daily_link.focus()
            with page.expect_download(timeout=10000) as daily_download:
                page.keyboard.press('Enter')
        else:
            with page.expect_download(timeout=10000) as daily_download:
                daily_link.click()
        assert daily_download.value.suggested_filename == 'dayflare-30-all-daily.csv'
        assert_no_horizontal_overflow(page, 'cohort-daily-csv', width)

        screenshot(page, width, 'overview')
        assert_no_horizontal_overflow(page, 'overview', width)

        if width == 390:
            # The previous native CSV download leaves keyboard focus on its link.
            # Reload before separately testing first-Tab/skip-link navigation.
            page.reload(wait_until='load')
            assert page.locator('.tile').count() == 30
            page.keyboard.press('Tab')
            assert page.locator('.skip').evaluate('(e) => document.activeElement === e')
            page.keyboard.press('Enter')
            assert page.url.endswith('#discover')
            page.get_by_role('searchbox', name='Search selected articles').focus()
            assert page.get_by_role('searchbox').evaluate('(e) => document.activeElement === e')

        # Native evidence-led highlights must be computed from the same card values.
        spotlights = page.locator('#spotlights a.spotlight')
        assert spotlights.count() == 2
        all_changes = page.locator('.tile').evaluate_all(
            '(nodes) => nodes.map(n => Number(n.dataset.delta))')
        for direction, best in (('positive', max(all_changes)),
                                ('negative', min(all_changes))):
            link = page.locator('#spotlights a.spotlight[data-direction="' + direction + '"]')
            assert link.count() == 1 and link.is_visible()
            target = link.get_attribute('href')
            assert target and target.startswith('#page-')
            tile = page.locator(target)
            assert tile.count() == 1
            assert float(tile.get_attribute('data-delta')) == best
            assert 'selected 30 only' in link.inner_text()
            assert 'prior four-week median' in link.inner_text()
        first = page.locator('#spotlights a.spotlight[data-direction="positive"]')
        target = first.get_attribute('href')
        if width == 390:
            first.focus()
            assert first.evaluate('(e) => document.activeElement === e')
            page.keyboard.press('Enter')
        else:
            first.click()
        assert page.url.endswith(target)
        assert page.locator(target).is_visible()
        assert_no_horizontal_overflow(page, 'spotlight-journey', width)
        page.goto(url, wait_until='load', timeout=18000)

        # Preserve offline default order; discover signed weekly gains and losses.
        order = page.get_by_label('Order by requests or measured change')
        def deltas():
            return page.locator('.tile').evaluate_all(
                '(nodes) => nodes.map(n => Number(n.dataset.delta))')
        original = deltas()
        assert len(original) == 30
        assert original == sorted(original, key=lambda d: -abs(d))
        assert any(d > 0 for d in original) and any(d < 0 for d in original)
        order.select_option('increase')
        assert deltas() == sorted(original, reverse=True)
        assert_no_horizontal_overflow(page, 'increase-sorted', width)
        order.select_option('decrease')
        assert deltas() == sorted(original)
        assert_no_horizontal_overflow(page, 'decrease-sorted', width)
        # A separate 34-transition day-to-day signal, never a weekly-change alias.
        rise_source = page.locator('script#dataset').evaluate('(e) => JSON.parse(e.textContent)')
        def daily_gains():
            return page.locator('.tile').evaluate_all(
                '(nodes) => nodes.map(n => Number(n.dataset.dailyRise))')
        initial_rises = daily_gains()
        card_ids = page.locator('.tile').evaluate_all('(nodes) => nodes.map(n => n.dataset.pageId)')
        for card_id, card_rise in zip(card_ids, initial_rises):
            values = rise_source['rows'][card_id]['values']
            assert len(values) == 35
            assert card_rise == max([0] + [values[i] - values[i - 1] for i in range(1, 35)])
        order.select_option('daily-rise')
        assert daily_gains() == sorted(initial_rises, reverse=True)
        top = page.locator('.tile').first
        assert int(top.get_attribute('data-daily-rise')) > 0
        rise_jump = top.locator('.rise-jump')
        jump_target = rise_jump.get_attribute('href')
        assert jump_target and jump_target.startswith('#day-page-')
        if width == 390:
            rise_jump.focus()
            page.keyboard.press('Enter')
        else:
            rise_jump.click()
        assert page.url.endswith(jump_target)
        assert top.locator('details').evaluate('(e) => e.open')
        row = top.locator(jump_target)
        assert row.is_visible()
        assert row.locator('td').inner_text().replace(',', '').isdigit()
        assert row.locator('th').inner_text() in rise_source['dates']
        top.locator('details').evaluate('(e) => e.open = false')
        assert_no_horizontal_overflow(page, 'daily-rise-sorted-and-evidence', width)
        # Independent positive daily declines on exact same 34 UTC transitions.
        def daily_falls():
            return page.locator('.tile').evaluate_all(
                '(nodes) => nodes.map(n => Number(n.dataset.dailyFall))')
        initial_falls = daily_falls()
        fall_ids = page.locator('.tile').evaluate_all('(nodes) => nodes.map(n => n.dataset.pageId)')
        for card_id, card_fall in zip(fall_ids, initial_falls):
            values = rise_source['rows'][card_id]['values']
            assert card_fall == max([0] + [values[i - 1] - values[i] for i in range(1, 35)])
        order.select_option('daily-fall')
        assert daily_falls() == sorted(initial_falls, reverse=True)
        top_fall = page.locator('.tile').first
        assert int(top_fall.get_attribute('data-daily-fall')) > 0
        fall_jump = top_fall.locator('.fall-jump')
        fall_target = fall_jump.get_attribute('href')
        assert fall_target and fall_target.startswith('#day-page-')
        if width == 390:
            fall_jump.focus()
            page.keyboard.press('Enter')
        else:
            fall_jump.click()
        assert page.url.endswith(fall_target)
        assert top_fall.locator('details').evaluate('(e) => e.open')
        fall_row = top_fall.locator(fall_target)
        assert fall_row.is_visible()
        assert fall_row.locator('th').inner_text() in rise_source['dates']
        top_fall.locator('details').evaluate('(e) => e.open = false')
        assert_no_horizontal_overflow(page, 'daily-fall-sorted-and-evidence', width)
        order.select_option('volume')
        volumes = page.locator('.tile').evaluate_all(
            '(nodes) => nodes.map(n => Number(n.dataset.volume))')
        assert len(volumes) == 30 and all(v >= 0 for v in volumes)
        assert volumes == sorted(volumes, reverse=True)
        exact_volumes = page.locator('.tile').evaluate_all(
            '(nodes) => nodes.map(n => Number(n.querySelector(".metrics strong").textContent.replaceAll(",", "")))')
        assert volumes == exact_volumes, (volumes, exact_volumes)
        assert_no_horizontal_overflow(page, 'volume-sorted', width)
        order.select_option('magnitude')
        assert deltas() == original

        # Relative signed weekly change is a separate exact ratio of integers.
        # A zero-median title is incomparable, never a fabricated 0% change.
        relative = page.locator('.tile').evaluate_all(
            '(nodes) => nodes.map((n,i) => ({id:n.dataset.pageId, '
            'change:n.dataset.relativeChangeTwice, '
            'base:n.dataset.relativeBaselineTwice, original:i}))')
        assert len(relative) == 30
        assert all(int(item['base']) >= 0 for item in relative)
        for mode, descending in (('relative-rise', True), ('relative-fall', False)):
            expected = sorted(relative, key=lambda item: (
                int(item['base']) == 0,
                (-1 if descending else 1) *
                Fraction(int(item['change']), int(item['base']))
                if int(item['base']) else Fraction(0),
                item['original']))
            order.select_option(mode)
            actual = page.locator('.tile').evaluate_all(
                '(nodes) => nodes.map(n => n.dataset.pageId)')
            assert actual == [item['id'] for item in expected], (width, mode, actual)
            assert_no_horizontal_overflow(page, mode + '-sorted', width)
        order.select_option('magnitude')
        assert deltas() == original

        # Exact filtered export follows the rendered, sorted stable-ID cards.
        visible_export = page.locator('#download-visible')
        assert visible_export.is_visible()
        def visible_records():
            csv_href = visible_export.get_attribute('href')
            assert csv_href and csv_href.startswith('data:text/csv;charset=utf-8,')
            return list(csv.reader(StringIO(unquote(csv_href.split(',', 1)[1]))))
        source = page.locator('script#dataset').evaluate('(e) => JSON.parse(e.textContent)')
        all_records = visible_records()
        assert len(all_records) == 30 * 35 + 1
        assert all_records[0] == ['utc_date', 'project_page_id', 'requests',
                                  'dataset_id', 'method_version']
        first_id = page.locator('.tile').first.get_attribute('data-page-id')
        assert all_records[1] == [source['dates'][0], first_id,
                                  str(source['rows'][first_id]['values'][0]), dataset, method]
        with page.expect_download(timeout=10000) as downloaded:
            visible_export.click()
        assert downloaded.value.suggested_filename == 'dayflare-30-visible.csv'
        assert_no_horizontal_overflow(page, 'full-visible-export', width)

        search = page.get_by_role('searchbox', name='Search selected articles')
        search.fill('this-text-should-match-no-real-topic-12345')
        assert page.locator('.tile:visible').count() == 0
        assert page.locator('#no-results').is_visible()
        assert page.locator('#result-count').inner_text() == '0 of 30 histories'
        assert visible_export.is_hidden() and visible_export.get_attribute('href') == ''
        screenshot(page, width, 'empty')
        search.fill('')
        assert page.locator('#no-results').is_hidden()
        page.get_by_label('Wikipedia edition').select_option('RU')
        visible = page.locator('.tile:visible')
        assert 0 < visible.count() < 30
        assert all(e == 'RU' for e in visible.evaluate_all('(nodes) => nodes.map(n => n.dataset.edition)'))
        ru_records = visible_records()
        assert len(ru_records) == 15 * 35 + 1
        selected = set(visible.evaluate_all('(nodes) => nodes.map(n => n.dataset.pageId)'))
        assert all(row[1] in selected and row[1].startswith('ru.wikipedia:')
                   for row in ru_records[1:])
        assert ru_records[1][2] == str(source['rows'][ru_records[1][1]]['values'][0])
        page.get_by_label('Wikipedia edition').select_option('')
        assert page.locator('.tile:visible').count() == 30
        assert len(visible_records()) == 1051

        # A Russian Cyrillic ё title remains discoverable when the keyboard types е.
        # Search equivalence is never used as evidence for changing page identity.
        assert page.locator('#search-hint').is_visible()
        yo_candidates = page.locator('.tile[data-edition="RU"]').evaluate_all(
            "(nodes) => nodes.filter(n => /ё/i.test(n.dataset.text)).map(n => n.id)")
        assert yo_candidates, 'The retained RU cohort must contain a ё spelling example'
        yo_tile = page.locator('#' + yo_candidates[0])
        source_title = yo_tile.locator('h3').inner_text()
        query = source_title.replace('ё', 'е').replace('Ё', 'Е')
        search.fill(query)
        assert search.input_value() == query
        assert yo_tile.is_visible()
        assert yo_tile.locator('h3').inner_text() == source_title
        page.get_by_label('Wikipedia edition').select_option('EN')
        assert yo_tile.is_hidden()
        page.get_by_label('Wikipedia edition').select_option('RU')
        assert yo_tile.is_visible()
        assert_no_horizontal_overflow(page, 'russian-yo-search', width)
        search.fill('')
        page.get_by_label('Wikipedia edition').select_option('')
        assert page.locator('.tile:visible').count() == 30

        # Real card-to-pair journey: preserve a stable ID, navigate and focus the second field.
        shortcut = page.locator('.tile').first.locator('.compare-jump')
        target_id = shortcut.get_attribute('data-compare-id')
        if width == 390:
            shortcut.focus()
            page.keyboard.press('Enter')
        else:
            shortcut.click()
        assert page.url.endswith('#compare')
        assert page.locator('#left').input_value() == target_id
        assert page.locator('#right').input_value() == ''
        assert page.locator('#right').evaluate('(e) => document.activeElement === e')
        assert page.locator('#download-csv').is_hidden()
        assert 'Choose a second article' in page.locator('#compare-message').inner_text()
        assert_no_horizontal_overflow(page, 'card-to-comparison', width)

        article = page.locator('.tile').first
        article.locator('summary').click()
        assert article.locator('details').evaluate('(e) => e.open')
        assert article.locator('.tables table').count() == 2
        assert article.locator('.tables table').nth(1).locator('tbody tr').count() == 35
        assert article.locator('.links a').count() == 3
        single = article.locator('.article-csv')
        assert single.is_visible()
        single_href = single.get_attribute('href')
        assert single_href and single_href.startswith('data:text/csv;charset=utf-8,')
        single_records = list(csv.reader(StringIO(unquote(single_href.split(',', 1)[1]))))
        single_id = article.get_attribute('data-page-id')
        assert len(single_records) == 36
        assert single_records[0] == ['utc_date', 'project_page_id', 'requests',
                                     'dataset_id', 'method_version']
        assert single_records[1] == [source['dates'][0], single_id,
                                     str(source['rows'][single_id]['values'][0]), dataset, method]
        assert single_records[-1] == [source['dates'][-1], single_id,
                                      str(source['rows'][single_id]['values'][-1]), dataset, method]
        with page.expect_download(timeout=10000) as downloaded_single:
            single.click()
        assert downloaded_single.value.suggested_filename.startswith('dayflare-')
        assert downloaded_single.value.suggested_filename.endswith('-35day.csv')
        screenshot(page, width, 'detail')
        assert_no_horizontal_overflow(page, 'detail', width)

        left = page.locator('#left')
        right = page.locator('#right')
        options = left.locator('option').evaluate_all('(nodes) => nodes.map(n => n.value).filter(Boolean)')
        assert len(options) == 30 and options[0] != options[1]
        left.select_option(options[0])
        right.select_option(options[0])
        assert page.locator('#download-csv').is_hidden()
        assert page.locator('#share-summary').is_hidden()
        assert page.locator('#copy-summary').is_hidden()
        right.select_option(options[1])
        assert page.locator('#comparison > table tbody tr').count() == 5
        chart = page.locator('#comparison .pair-chart')
        assert chart.is_visible()
        assert 'One shared zero-based scale' in chart.locator('figcaption').inner_text()
        assert chart.locator('.pair-week').count() == 5
        assert chart.locator('.pair-weeks').get_attribute('aria-hidden') == 'true'
        bars = chart.locator('.pair-bar').evaluate_all('(nodes) => nodes.map(n => parseFloat(n.style.height))')
        assert len(bars) == 10 and all(0 <= h <= 112 for h in bars)
        assert abs(max(bars) - 112) < 0.00001
        export = page.locator('#download-csv')
        assert export.is_visible()
        href = export.get_attribute('href')
        assert href and href.startswith('data:text/csv;charset=utf-8,')
        records = list(csv.reader(StringIO(unquote(href.split(',', 1)[1]))))
        assert len(records) == 36
        assert records[0] == ['utc_date', 'left_page_id', 'left_requests', 'right_page_id',
                              'right_requests', 'dataset_id', 'method_version']
        observed = page.locator('script#dataset').evaluate('(e) => JSON.parse(e.textContent)')
        text_summary = page.locator('#share-summary')
        assert text_summary.is_visible()
        assert page.locator('#copy-summary').is_visible()
        evidence = text_summary.input_value()
        assert observed['dataset'] in evidence and observed['method'] in evidence
        assert observed['retrieved'] in evidence
        assert options[0] in evidence and options[1] in evidence
        assert observed['rows'][options[0]]['source_url'] in evidence
        assert observed['rows'][options[1]]['body_sha256'] in evidence
        for pos, identity in enumerate((options[0], options[1])):
            entry = observed['rows'][identity]
            totals = [sum(entry['values'][i:i + 7]) for i in (0, 7, 14, 21, 28)]
            baseline = sorted(totals[:4])
            middle = (baseline[1] + baseline[2]) / 2
            delta = totals[4] - middle
            label = ('A' if pos == 0 else 'B') + ': '
            assert label + entry['edition'] + ' Wikipedia' in evidence
            for i, n in enumerate(totals):
                assert (f'W{i + 1} {observed["dates"][i * 7]}–'
                        f'{observed["dates"][i * 7 + 6]} UTC: {n:,} requests') in evidence
            signed = ('+' if delta > 0 else '') + f'{delta:,.1f}'.rstrip('0').rstrip('.')
            assert f'W5 minus median: {signed} requests' in evidence
        assert 'not unique people' in evidence
        page.locator('#copy-summary').click()
        page.wait_for_function("document.getElementById('compare-message').textContent.toLowerCase().includes('summary')")
        daily = chart.locator('details.pair-daily')
        assert daily.count() == 1 and not daily.evaluate('(e) => e.open')
        daily.locator('summary').focus()
        page.keyboard.press('Enter')
        assert daily.evaluate('(e) => e.open')
        daily_rows = daily.locator('table tbody tr')
        assert daily_rows.count() == 35
        assert daily.locator('table thead th').all_inner_texts() == ['UTC date', 'A · EN' if observed['rows'][options[0]]['edition'] == 'EN' else 'A · RU',
                                                                    'B · EN' if observed['rows'][options[1]]['edition'] == 'EN' else 'B · RU']
        for index in (0, 17, 34):
            cells = daily_rows.nth(index).locator('th,td').all_inner_texts()
            assert cells == [observed['dates'][index],
                             f"{observed['rows'][options[0]]['values'][index]:,}",
                             f"{observed['rows'][options[1]]['values'][index]:,}"], (width, index, cells)
        screenshot(page, width, 'comparison-daily')
        assert_no_horizontal_overflow(page, 'comparison-daily', width)
        daily.locator('summary').click()
        assert not daily.evaluate('(e) => e.open')
        for week in range(5):
            exact = f"{observed['dates'][week * 7]}–{observed['dates'][week * 7 + 6]} UTC"
            static_label = page.locator('.tile').first.locator('.tables table').first.locator('tbody th').nth(week)
            compare_label = page.locator('#comparison > table tbody th').nth(week)
            assert exact in static_label.inner_text(), (week, static_label.inner_text())
            assert exact in compare_label.inner_text(), (week, compare_label.inner_text())
            assert f'W{week + 1}' in compare_label.inner_text()
        assert 'W1–W5 map to inclusive UTC date ranges' in chart.locator('figcaption').inner_text()
        for index, record in enumerate(records[1:]):
            assert record == [observed['dates'][index], options[0],
                              str(observed['rows'][options[0]]['values'][index]), options[1],
                              str(observed['rows'][options[1]]['values'][index]),
                              dataset, method]
        with page.expect_download(timeout=10000) as downloaded:
            export.click()
        assert downloaded.value.suggested_filename == 'dayflare-30-pair.csv'
        assert page.locator('#invalid-link').is_hidden()
        # Type rather than fill: live input must retain the word separator and caret.
        search.fill('')
        search.press_sequentially('Black hole', delay=10)
        assert search.input_value() == 'Black hole'
        assert page.locator('.tile:visible').count() >= 1
        page.get_by_label('Wikipedia edition').select_option('EN')
        order.select_option('daily-fall')
        assert page.locator('.tile:visible').count() >= 1
        share = page.locator('#share-field').input_value()
        params = dict(parse_qsl(urlsplit(share).query, keep_blank_values=True))
        assert params == {'dataset': dataset, 'method': method, 'left': options[0], 'right': options[1],
                          'q': 'Black hole', 'ed': 'EN', 'order': 'daily-fall'}
        screenshot(page, width, 'comparison')
        assert_no_horizontal_overflow(page, 'comparison', width)

        restored = page.goto(share, wait_until='load', timeout=18000)
        assert restored and restored.status == 200
        assert page.locator('#comparison > table tbody tr').count() == 5
        assert page.locator('#left').input_value() == options[0]
        assert page.locator('#right').input_value() == options[1]
        assert page.locator('#invalid-link').is_hidden()
        assert page.locator('#search').input_value() == 'Black hole'
        assert page.locator('#edition').input_value() == 'EN'
        assert page.locator('#sort').input_value() == 'daily-fall'
        assert page.locator('.tile:visible').count() >= 1
        assert_no_horizontal_overflow(page, 'rich-share-restored', width)
        # Dataset/method-bound links also restore the new relative ordering.
        order.select_option('relative-rise')
        relative_share = page.locator('#share-field').input_value()
        assert dict(parse_qsl(urlsplit(relative_share).query))['order'] == 'relative-rise'
        response = page.goto(relative_share, wait_until='load', timeout=18000)
        assert response and response.status == 200
        assert page.locator('#sort').input_value() == 'relative-rise'
        assert page.locator('#comparison > table tbody tr').count() == 5
        assert page.locator('#invalid-link').is_hidden()
        assert_no_horizontal_overflow(page, 'relative-share-restored', width)

        # Existing four-key URLs remain valid and restore default discovery controls.
        parts = urlsplit(share)
        legacy_keys = {'dataset', 'method', 'left', 'right'}
        legacy = urlunsplit(parts._replace(query=urlencode(
            [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
             if key in legacy_keys])))
        legacy_response = page.goto(legacy, wait_until='load', timeout=18000)
        assert legacy_response and legacy_response.status == 200
        assert page.locator('#comparison > table tbody tr').count() == 5
        assert page.locator('#search').input_value() == ''
        assert page.locator('#edition').input_value() == ''
        assert page.locator('#sort').input_value() == 'magnitude'
        assert page.locator('#invalid-link').is_hidden()

        invalid = page.goto(stale_dataset_url(share), wait_until='load', timeout=18000)
        assert invalid and invalid.status == 200
        assert page.locator('#invalid-link').is_visible()
        assert page.locator('#download-csv').is_hidden()
        assert page.locator('#share-summary').is_hidden()
        assert page.locator('#copy-summary').is_hidden()
        assert 'Incompatible' in page.locator('#compare-message').inner_text()
        screenshot(page, width, 'incompatible')
        page.locator('#left').select_option(options[0])
        page.locator('#right').select_option(options[1])
        assert page.locator('#comparison > table tbody tr').count() == 5
        assert page.locator('#invalid-link').is_hidden()
        assert page.locator('#download-csv').is_visible()
        assert page.locator('#share-summary').is_visible()
        assert 'no-longer-this-dataset' not in page.locator('#share-field').input_value()
        screenshot(page, width, 'recovered')
        assert_no_horizontal_overflow(page, 'recovered', width)
        # Switching from an existing pair to its selected second card must clear the duplicate.
        page.locator('.compare-jump[data-compare-id="' + options[1] + '"]').click()
        assert page.locator('#left').input_value() == options[1]
        assert page.locator('#right').input_value() == ''
        assert page.locator('#comparison').locator('table').count() == 0
        assert page.locator('#download-csv').is_hidden()
        assert page.locator('#share-summary').is_hidden()
        assert page.locator('#copy-summary').is_hidden()
        assert page.locator('#invalid-link').is_hidden()
        assert not errors, errors
        assert requests and all(urlsplit(request).hostname == '127.0.0.1' for request in requests), requests
    finally:
        context.close()


def no_javascript(browser, url: str) -> None:
    context = browser.new_context(viewport={'width': 390, 'height': 840},
                                  java_script_enabled=False, reduced_motion='reduce',
                                  accept_downloads=True)
    try:
        page = context.new_page()
        response = page.goto(url, wait_until='load', timeout=18000)
        assert response and response.status == 200
        assert page.locator('.tile').count() == 30
        # No-JS pages have all measured tables, but no dead search/compare buttons.
        assert page.locator('.controls').is_hidden()
        assert page.locator('#compare').is_hidden()
        assert page.locator('.compare-jump').first.is_hidden()
        assert page.locator('.spotlight-pair').is_hidden()
        # Playwright text selectors skip <noscript> even when the browser renders it.
        note = page.locator('noscript p.warning[role="note"]')
        assert note.is_visible()
        assert note.locator('strong').inner_text() == 'JavaScript is disabled.'
        assert 'All 30 selected articles' in note.inner_text()
        static_weekly = page.locator('a.cohort-csv')
        assert static_weekly.is_visible()
        assert len(list(csv.DictReader(StringIO(unquote(
            static_weekly.get_attribute('href').split(',', 1)[1]))))) == 30
        static_weekly.focus()
        assert static_weekly.evaluate('(e) => document.activeElement === e')
        with page.expect_download(timeout=10000) as downloaded_weekly:
            page.keyboard.press('Enter')
        assert downloaded_weekly.value.suggested_filename == 'dayflare-30-weekly-summary.csv'
        daily_cohort = page.locator('a.cohort-daily')
        assert daily_cohort.is_visible()
        assert len(list(csv.DictReader(StringIO(unquote(
            daily_cohort.get_attribute('href').split(',', 1)[1]))))) == 1050
        daily_cohort.focus()
        assert daily_cohort.evaluate('(e) => document.activeElement === e')
        with page.expect_download(timeout=10000) as downloaded_daily:
            page.keyboard.press('Enter')
        assert downloaded_daily.value.suggested_filename == 'dayflare-30-all-daily.csv'
        assert page.locator('.daily-rise').count() == 30
        assert page.locator('.daily-fall').count() == 30
        assert page.locator('.daily-rise').first.is_visible()
        assert page.locator('.daily-fall').first.is_visible()
        assert 'day' in page.locator('.daily-rise').first.inner_text()
        spotlights = page.locator('#spotlights a.spotlight')
        assert spotlights.count() == 2 and spotlights.first.is_visible()
        target = spotlights.first.get_attribute('href')
        assert target and page.locator(target).count() == 1
        spotlights.first.focus()
        assert spotlights.first.evaluate('(e) => document.activeElement === e')
        page.keyboard.press('Enter')
        assert page.url.endswith(target)
        assert page.locator(target).is_visible()
        article = page.locator('.tile').first
        article.locator('summary').click()
        assert article.locator('.tables table').nth(1).locator('tbody tr').count() == 35
        assert article.locator('.tables table').first.locator('tbody .week-date').count() == 5
        rise_jump = article.locator('.rise-jump')
        if rise_jump.count():
            target = rise_jump.get_attribute('href')
            assert target and article.locator(target).count() == 1
            day = article.locator(target)
            assert day.is_visible() and day.locator('td').inner_text()
        fall_jump = article.locator('.fall-jump')
        if fall_jump.count():
            target = fall_jump.get_attribute('href')
            assert target and article.locator(target).count() == 1
            assert article.locator(target).is_visible()
        static_csv = article.locator('.article-csv')
        assert static_csv.is_visible(), 'No-JS article export must remain usable'
        csv_href = static_csv.get_attribute('href')
        assert csv_href and csv_href.startswith('data:text/csv;charset=utf-8,')
        csv_rows = list(csv.reader(StringIO(unquote(csv_href.split(',', 1)[1]))))
        assert len(csv_rows) == 36
        assert csv_rows[0] == ['utc_date', 'project_page_id', 'requests',
                               'dataset_id', 'method_version']
        assert all(record[1] == article.get_attribute('data-page-id') for record in csv_rows[1:])
        static_csv.focus()
        assert static_csv.evaluate('(e) => document.activeElement === e')
        with page.expect_download(timeout=10000) as downloaded_static:
            page.keyboard.press('Enter')
        assert downloaded_static.value.suggested_filename.endswith('-35day.csv')
        assert_no_horizontal_overflow(page, 'nojs', 390)
        screenshot(page, 390, 'nojs')
    finally:
        context.close()



def assert_adjacent_controls(page, width):
    """Check individual controls, not just overall document overflow."""
    rects = page.locator('#controls input, #controls select').evaluate_all(
        """nodes => nodes.map(n => {
            const r = n.getBoundingClientRect();
            const p = n.closest('label').getBoundingClientRect();
            return [r.left, r.top, r.right, r.bottom, p.left, p.right];
        })""")
    assert len(rects) == 3
    for left, top, right, bottom, parent_left, parent_right in rects:
        assert parent_left - 0.5 <= left < right <= parent_right + 0.5, (width, rects)
        assert bottom - top >= 40, (width, rects)
    # Reserve room for the visible focus outline, even when controls wrap.
    for i, a in enumerate(rects):
        for b in rects[i + 1:]:
            assert max(b[0] - a[2], a[0] - b[2],
                       b[1] - a[3], a[1] - b[3]) >= 8, (width, rects)


def assert_adjacent_headings(card, width):
    headings = card.locator('thead th')
    assert headings.all_text_contents() == ['Date pair', 'Prior', 'Latest', 'Change']
    fits = headings.evaluate_all("""nodes => nodes.map(n => {
        const range = document.createRange();
        range.selectNodeContents(n);
        const rects = [...range.getClientRects()];
        const box = n.getBoundingClientRect();
        return rects.length === 1 && rects[0].left >= box.left - 0.5
            && rects[0].right <= box.right + 0.5;
    })""")
    assert all(fits), (width, fits)


def adjacent_acceptance(browser, url, rows, *, cohort='retained November capsule',
                        expected_html_sha256=None, historical_edition=False,
                        expected_csv_sha256=None):
    """Actual local HTTP Chromium on the supplied verified cohort, not Pages."""
    groups = {}
    for row in rows:
        groups.setdefault(row['project_page_id'], []).append(row)
    assert len(rows) == 210 and len(groups) == 30
    expected = {}
    for key, items in groups.items():
        assert len(items) == 7
        delta = sum(int(item['daily_step']) for item in items)
        assert all(int(item['weekly_step']) == delta for item in items)
        expected[key] = (key.split('.')[0],
                         'gain' if delta > 0 else 'loss' if delta < 0 else 'flat')
    pictures = OUT / 'adjacent'
    pictures.mkdir(parents=True, exist_ok=True)
    for width in WIDTHS:
        context = browser.new_context(viewport={'width': width, 'height': 840},
                                      reduced_motion='reduce')
        errors, requests = [], []
        try:
            page = context.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('request', lambda request: requests.append(request.url))
            response = page.goto(url, wait_until='load', timeout=18000)
            assert response and response.status == 200
            if expected_html_sha256 is not None:
                assert sha256(response.body()).hexdigest() == expected_html_sha256
            header = page.locator('header').inner_text()
            assert ('Historical snapshot' if historical_edition else 'Offline candidate') in header
            if historical_edition:
                assert 'not a live feed' in header and 'Offline candidate' not in header
            else:
                assert page.locator('#adjacent-csv').count() == 0
            cards = page.locator('details[data-key]')
            assert cards.count() == 30
            assert cards.evaluate_all('(nodes) => nodes.map(n => n.dataset.key)') == list(groups)
            # Inspect exact DOM values even in collapsed native disclosures.
            for card in cards.all():
                key = card.get_attribute('data-key')
                edition, direction = expected[key]
                assert card.get_attribute('data-edition') == edition
                assert card.get_attribute('data-direction') == direction
                actual = card.locator('tbody tr').evaluate_all(
                    '(rs) => rs.map(r => [...r.cells].map(c => c.textContent))')
                items = groups[key]
                assert actual == [
                    [item['previous_date_utc'][5:] + ' → ' + item['latest_date_utc'][5:],
                     f"{int(item['previous_requests']):,}", f"{int(item['latest_requests']):,}",
                     f"{int(item['daily_step']):+,}" if int(item['daily_step']) else '0']
                    for item in items], (width, key, actual)
                sums = [sum(int(item[k]) for item in items)
                        for k in ('previous_requests', 'latest_requests', 'daily_step')]
                assert [int(t.replace(',', '')) for t in
                        card.locator('tfoot td').all_text_contents()] == sums
            assert_no_horizontal_overflow(page, 'adjacent-overview', width)
            assert_adjacent_controls(page, width)
            page.screenshot(path=str(pictures / f'{width}-overview.png'))
            page.keyboard.press('Tab')
            assert page.locator('.skip').evaluate('(el) => document.activeElement === el')
            page.keyboard.press('Enter')
            assert urlsplit(page.url).fragment == 'histories'
            assert page.locator('#histories').evaluate('(el) => document.activeElement === el')
            if historical_edition:
                assert_adjacent_download(page, expected_csv_sha256)
            search = page.locator('#q')
            edition_select = page.locator('#edition')
            direction_select = page.locator('#direction')
            def check_visible(keys):
                actual = page.locator('details[data-key]:visible').evaluate_all(
                    '(nodes) => nodes.map(n => n.dataset.key)')
                assert actual == keys, (width, actual, keys)
                assert page.locator('#status').inner_text() == f'{len(keys)} of 30 article histories'
                assert page.locator('#empty').is_visible() == (not keys)
                assert_no_horizontal_overflow(page, 'adjacent-filter', width)
            check_visible(list(groups))
            for edition in ('en', 'ru'):
                edition_select.select_option(edition)
                for direction in ('gain', 'loss', 'flat'):
                    direction_select.select_option(direction)
                    check_visible([key for key, pair in expected.items()
                                   if pair == (edition, direction)])
            edition_select.select_option('')
            direction_select.select_option('')
            search.fill('dayflare-no-match-987654321')
            check_visible([])
            assert search.evaluate('(el) => document.activeElement === el')
            search.scroll_into_view_if_needed()
            assert_adjacent_controls(page, width)
            page.screenshot(path=str(pictures / f'{width}-empty.png'))
            search.fill('')
            check_visible(list(groups))
            # Search an actual recorded title without title-based identity joins.
            key = next(iter(groups))
            title = groups[key][0]['title']
            search.fill(title)
            assert key in page.locator('details[data-key]:visible').evaluate_all(
                '(nodes) => nodes.map(n => n.dataset.key)')
            search.fill('')
            first = cards.first
            summary = first.locator('summary')
            summary.focus()
            summary.press('Enter')
            assert first.evaluate('(el) => el.open')
            assert first.locator('.chart .line').count() == 7
            assert first.locator('table').is_visible()
            assert first.locator('.chart').get_attribute('aria-hidden') == 'true'
            assert summary.evaluate('(el) => document.activeElement === el')
            assert_no_horizontal_overflow(page, 'adjacent-expanded', width)
            assert_adjacent_headings(first, width)
            first.scroll_into_view_if_needed()
            page.screenshot(path=str(pictures / f'{width}-detail.png'))
            assert not errors, errors
            assert requests and all(urlsplit(u).hostname == '127.0.0.1' for u in requests)
        finally:
            context.close()
    context = browser.new_context(viewport={'width': 390, 'height': 840},
                                  java_script_enabled=False)
    try:
        page = context.new_page()
        response = page.goto(url, wait_until='load', timeout=18000)
        assert response and response.status == 200
        if expected_html_sha256 is not None:
            assert sha256(response.body()).hexdigest() == expected_html_sha256
        assert page.locator('#controls').is_hidden()
        assert page.locator('details[data-key]:visible').count() == 30
        first = page.locator('details[data-key]').first
        first.locator('summary').press('Enter')
        assert first.evaluate('(el) => el.open')
        assert first.locator('tbody tr:visible').count() == 7
        assert_no_horizontal_overflow(page, 'adjacent-nojs', 390)
        assert_adjacent_headings(first, 390)
        first.scroll_into_view_if_needed()
        page.screenshot(path=str(pictures / '390-nojs.png'))
        if historical_edition:
            assert_adjacent_download(page, expected_csv_sha256)
    finally:
        context.close()
    expected_images = {f'{w}-{state}.png' for w in WIDTHS
                       for state in ('overview', 'empty', 'detail')} | {'390-nojs.png'}
    assert {p.name for p in pictures.glob('*.png')} == expected_images
    print(json.dumps({'status': 'ADJACENT_LOCAL_HTTP_PASS_UNPUBLISHED',
                      'cohort': cohort, 'html_sha256': expected_html_sha256, 'pairs': len(rows),
                      'histories': len(groups), 'screenshots': len(expected_images),
                      'widths': WIDTHS}, sort_keys=True))


def assert_adjacent_download(page, expected_csv_sha256):
    link = page.locator('#adjacent-csv')
    assert expected_csv_sha256 and link.is_visible()
    filename = 'adjacent-days-30-2026-12-08.csv'
    assert link.get_attribute('href') == filename
    assert link.get_attribute('download') is not None
    link.focus()
    assert link.evaluate('(el) => document.activeElement === el')
    with page.expect_download() as pending:
        page.keyboard.press('Enter')
    download = pending.value
    assert download.suggested_filename == filename
    assert sha256(download.path().read_bytes()).hexdigest() == expected_csv_sha256


def build_adjacent_fixture(destination):
    from tools.m1_30_adjacent_view import export as export_view
    from tools.m1_30_adjacent_days import export as export_csv
    capsule = ROOT / 'evidence/m1-30-20261124-source.xz.b64'
    capsule_pin = '10d7fa4ed4b7c2bdab98d3c7d4c64a70d12b27aa15df5d4fd67f16194b93c543'
    original_pin = '1721869d687dd5f1b08b9ba9dcd963f8477299151f7f1c5f24090222c14fc305'
    export_view(capsule, destination / 'adjacent.html', original_pin, capsule_pin=capsule_pin)
    csv_bytes = export_csv(capsule, destination.parent / 'adjacent.csv',
                           original_pin, capsule_pin=capsule_pin)
    return list(csv.DictReader(StringIO(csv_bytes.decode('utf-8'))))


def dec08_adjacent_main(html_path, csv_path, output, *, historical_edition=False):
    """Check the separately pinned Dec8 CLI outputs, never a substitute fixture."""
    global OUT
    html = html_path.read_bytes()
    csv_bytes = csv_path.read_bytes()
    html_pin = '8bc60e5bb03d3ab2a18bf48948296a3e8c24d705392bac0683cfde35b4e38c8e'
    if historical_edition:
        html_pin = '4dc09094d9151a0ec2b03b4ce9725d1aec0eeef1c73414a7d1aa99945e5be187'
    csv_pin = 'fcaf0ca5812f49e27666992d688432dcabc7023e728bed999d56f8aa40abc937'
    assert sha256(html).hexdigest() == html_pin
    assert sha256(csv_bytes).hexdigest() == csv_pin
    rows = list(csv.DictReader(StringIO(csv_bytes.decode('utf-8'))))
    assert {row['previous_date_utc'] for row in rows} == {
        f'2026-11-{day:02d}' for day in range(25, 31)} | {'2026-12-01'}
    assert {row['latest_date_utc'] for row in rows} == {
        f'2026-12-{day:02d}' for day in range(2, 9)}
    output.mkdir(parents=True, exist_ok=False)
    OUT = output
    with tempfile.TemporaryDirectory(prefix='dayflare-dec08-adjacent-') as tmp:
        site = Path(tmp) / 'Dayflare'
        site.mkdir()
        (site / 'adjacent.html').write_bytes(html)
        if historical_edition:
            (site / 'adjacent-days-30-2026-12-08.csv').write_bytes(csv_bytes)
        with server(Path(tmp)) as root:
            with sync_playwright() as playwright:
                browser = launch_chromium(playwright)
                try:
                    adjacent_acceptance(browser, root + 'adjacent.html', rows,
                                        cohort='Dec8 original archive',
                                        expected_html_sha256=html_pin,
                                        historical_edition=historical_edition,
                                        expected_csv_sha256=csv_pin)
                finally:
                    browser.close()
    pictures = sorted((output / 'adjacent').glob('*.png'))
    assert len(pictures) == 10
    receipt = {'status': 'DEC08_ADJACENT_HOSTED_CANDIDATE_LOCAL_HTTP_PASS_UNPUBLISHED'
                         if historical_edition else 'DEC08_ADJACENT_LOCAL_HTTP_PASS_UNPUBLISHED',
               'html_sha256': html_pin, 'csv_sha256': csv_pin,
               'histories': 30, 'pairs': len(rows), 'widths': WIDTHS,
               'screenshots': {p.name: sha256(p.read_bytes()).hexdigest()
                               for p in pictures}}
    (output / 'receipt.json').write_text(json.dumps(receipt, sort_keys=True) + '\n',
                                         encoding='utf-8')
    print(json.dumps(receipt, sort_keys=True))


def main() -> None:
    _, candidate = read_candidate()
    html = render(candidate)
    assert html == render(candidate), 'nondeterministic reader build'
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='dayflare-30-http-') as tmp:
        site = Path(tmp) / 'Dayflare'
        site.mkdir()
        (site / 'reader.html').write_bytes(html)
        adjacent_rows = build_adjacent_fixture(site)
        with server(Path(tmp)) as root:
            with sync_playwright() as playwright:
                browser = launch_chromium(playwright)
                try:
                    for width in WIDTHS:
                        visitor(browser, root + 'reader.html', width,
                                candidate['dataset_id'], candidate['method_version'])
                    no_javascript(browser, root + 'reader.html')
                    adjacent_acceptance(browser, root + 'adjacent.html', adjacent_rows)
                finally:
                    browser.close()
    images = sorted(OUT.glob('*.png'))
    expected = {f'{width}-{state}.png' for width in WIDTHS
                for state in ('overview', 'empty', 'detail', 'comparison-daily',
                              'comparison', 'incompatible', 'recovered')}
    expected.add('390-nojs.png')
    assert {p.name for p in images} == expected, [p.name for p in images]
    print(json.dumps({'status': 'LOCAL_HTTP_CHROMIUM_PASS_UNPUBLISHED',
                      'screenshots': len(images), 'widths': WIDTHS,
                      'dataset': candidate['dataset_id']}, sort_keys=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dec08-adjacent', nargs=3, type=Path,
                        metavar=('HTML', 'CSV', 'OUTPUT'))
    parser.add_argument('--historical-edition', action='store_true')
    args = parser.parse_args()
    if args.dec08_adjacent is None:
        if args.historical_edition:
            parser.error('--historical-edition requires --dec08-adjacent')
        main()
    else:
        dec08_adjacent_main(*args.dec08_adjacent, historical_edition=args.historical_edition)
