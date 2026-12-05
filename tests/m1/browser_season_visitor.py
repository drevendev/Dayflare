"""Hosted Chromium acceptance of the exact offline historical-title reader."""
import argparse
from fractions import Fraction
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread
from zipfile import ZipFile

from playwright.sync_api import sync_playwright, expect

ZIP_PIN = '4d5af594ebb2ae1591bd3eecf6f3fafd95bf704a4d7574fbb1c4da4c4fe99cc4'
HTML_PIN = '6571100193be33b9851e62718ac88d820e235aa3bdbea2998aa4837092cab306'
ATLAS_URL = 'https://drevendev.github.io/Dayflare/dayflare-10-2026-12-01-signal.html'
IDS = ('en-wikipedia-4444', 'ru-wikipedia-125662', 'en-wikipedia-316480', 'ru-wikipedia-2214990')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def count(text):
    return Fraction(text.replace(',', '').replace('−', '-'))


def accept(archive, reader, output):
    assert archive.stat().st_size == 43067 and digest(archive) == ZIP_PIN
    assert reader.stat().st_size == 11143 and digest(reader) == HTML_PIN
    with ZipFile(archive) as source:
        report = json.loads(source.read('report.json'))
        atlas = source.read('atlas.html').decode('utf-8')
    assert len(report['rows']) == 4
    assert all(f'id="detail-{key}"' in atlas for key in IDS)
    output.mkdir(parents=True, exist_ok=False)
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=reader.resolve().parent))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f'http://127.0.0.1:{server.server_port}/{reader.name}'
    receipts = []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                for width, height in ((320, 700), (390, 844), (1280, 900)):
                    context = browser.new_context(viewport={'width': width, 'height': height}, java_script_enabled=False)
                    try:
                        page = context.new_page()
                        response = page.goto(url, wait_until='load', timeout=15000)
                        assert response and response.status == 200 and sha256(response.body()).hexdigest() == HTML_PIN
                        expect(page.locator('h1')).to_have_count(1)
                        expect(page.locator('main')).to_contain_text('420 daily counts')
                        expect(page.locator('main')).to_contain_text('Historical page identity is unknown')
                        expect(page.locator('main')).to_contain_text('do not establish seasonality')
                        sections = page.locator('main > section')
                        expect(sections).to_have_count(4)
                        expect(page.locator('article')).to_have_count(12)
                        expect(page.locator('.weeks li')).to_have_count(60)
                        expect(page.locator('article dl dd')).to_have_count(48)
                        for i, row in enumerate(report['rows']):
                            section = sections.nth(i)
                            expect(section.locator('h2')).to_contain_text(row['title'])
                            expect(section.locator('a')).to_have_attribute('href', ATLAS_URL + '#detail-' + IDS[i])
                            cards = section.locator('article')
                            expect(cards).to_have_count(3)
                            for j, window in enumerate(row['windows']):
                                card = cards.nth(j)
                                expect(card.locator('h3')).to_have_text(window['start'] + ' – ' + window['end'])
                                assert count(card.locator('.lead').inner_text().split()[0]) == window['latest']
                                assert [count(x) for x in card.locator('.weeks strong').all_inner_texts()] == window['weekly']
                                metrics = card.locator('dd')
                                for k, field in enumerate(('prior_median_exact', 'median_delta_exact', 'adjacent_delta')):
                                    assert count(metrics.nth(k).inner_text()) == Fraction(window[field])
                                ratio = Fraction(window['relative_lift_exact'])
                                shown = metrics.nth(3).inner_text().splitlines()[0]
                                assert shown.endswith('%') and count(shown[:-1]) == Fraction(round(ratio * 10000), 100)
                                expect(metrics.nth(3).locator('small')).to_have_text('Exact ratio: ' + str(ratio))
                        # No JS is needed by the visitor; evaluate is a test-only geometry probe.
                        geometry = page.evaluate('''() => ({
                          viewport: innerWidth, document: document.documentElement.scrollWidth,
                          clipped: [...document.querySelectorAll('article, .weeks li, dd, h3, a')].filter(e => {
                            const b=e.getBoundingClientRect();
                            return b.left < -1 || b.right > innerWidth+1 || e.scrollWidth > e.clientWidth+1;
                          }).map(e=>e.textContent.slice(0,80))
                        })''')
                        assert geometry['document'] <= width and not geometry['clipped'], geometry
                        screenshots = []
                        def capture(name):
                            path = output / f'{width}-{name}.png'
                            page.screenshot(path=str(path), animations='disabled')
                            screenshots.append({'file': path.name, 'sha256': digest(path)})
                        capture('hero')
                        for i in range(4):
                            sections.nth(i).locator('article').first.scroll_into_view_if_needed()
                            capture(f'section-{i+1}')
                        page.locator('article').last.scroll_into_view_if_needed()
                        capture('last-card')
                        page.reload(wait_until='load')
                        links = page.locator('a')
                        expect(links).to_have_count(6)
                        for i in range(6):
                            page.keyboard.press('Tab')
                            link = links.nth(i)
                            expect(link).to_be_focused()
                            assert link.evaluate("e => e.matches(':focus-visible') && getComputedStyle(e).outlineStyle !== 'none'")
                        expect(links.last).to_have_attribute('href', 'https://github.com/drevendev/Dayflare')
                        capture('keyboard-focus')
                        receipts.append({'width': width, 'height': height, 'geometry': geometry, 'cards': 12,
                                         'weekly_counts': 60, 'metrics': 48, 'keyboard_links': 6, 'screenshots': screenshots})
                    finally:
                        context.close()
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    (output / 'receipt.json').write_text(json.dumps({'status': 'LOCAL_HTTP_NOT_PUBLISHED', 'archive_sha256': ZIP_PIN,
        'html_sha256': HTML_PIN, 'javascript_enabled': False, 'viewports': receipts}, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('reader', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    accept(args.archive, args.reader, args.output)
