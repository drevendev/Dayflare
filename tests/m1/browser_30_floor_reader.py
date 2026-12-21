"""Check the dated floor reader in the established read-only browser lane."""
import argparse
import csv
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading

from playwright.sync_api import expect, sync_playwright

SWEEP_PIN = '53957533c108e2d864c72881da6b77b26beb8e880ace46d2e336f5541ecf6714'
SOURCE_PIN = 'cc8e89f898de942e09678c762c9ea415b0dba211de7de455e842ef9a00bb9b0f'
CATEGORIES = ('stable', 'full_sensitive', 'omission_only', 'none')
SCENARIOS = ('full', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def check(browser, url, rows, pin, output, width, height, hosted=False):
    page = browser.new_page(viewport={'width': width, 'height': height},
                            java_script_enabled=False, reduced_motion='reduce', accept_downloads=True)
    external = []
    errors = []
    allowed = {url, url.rsplit('/', 1)[0] + '/favicon.ico'}
    if hosted:
        allowed.add(url.rsplit('/', 1)[0] + '/joint-floors-30-2026-12-08.csv')
    def route(request_route):
        if request_route.request.url in allowed:
            request_route.continue_()
        else:
            external.append(request_route.request.url)
            request_route.abort()
    page.route('**/*', route)
    page.on('pageerror', lambda error: errors.append(str(error)))
    shots = []
    def capture(name, locator=None):
        path = output / f'floor-{width}-{name}.png'
        target = locator if locator is not None else page
        target.screenshot(path=str(path), animations='disabled')
        shots.append({'path': path.name, 'sha256': sha256(path.read_bytes()).hexdigest()})
    def no_overflow():
        assert page.evaluate('document.documentElement.scrollWidth <= document.documentElement.clientWidth')
    try:
        response = page.goto(url, wait_until='load')
        assert response is not None and response.ok
        assert response.headers['content-type'].startswith('text/html')
        assert sha256(response.body()).hexdigest() == pin
        expect(page.locator('#cutoffs a')).to_have_count(5)
        expect(page.locator('details[open]')).to_have_count(0)
        expect(page.locator('main')).to_contain_text(SOURCE_PIN)
        expect(page.locator('main')).to_contain_text(SWEEP_PIN)
        # Capture the untouched initial viewport before clicks can restore scroll.
        assert page.evaluate('window.scrollY === 0')
        expect(page.locator('h1')).to_be_in_viewport(ratio=1)
        expect(page.locator('#cutoffs a').first).to_be_in_viewport()
        no_overflow()
        capture('overview')
        link = page.locator('#cutoffs a').first
        page.keyboard.press('Tab')
        expect(link).to_be_focused()
        assert link.evaluate("el => el.matches(':focus-visible') && parseFloat(getComputedStyle(el).outlineWidth) >= 2")
        assert link.bounding_box()['height'] >= 44
        page.keyboard.press('Enter')
        expect(page).to_have_url(url + '#floor-0')
        summary = page.locator('#floor-0 summary')
        summary.focus()
        page.keyboard.press('Enter')
        expect(page.locator('#floor-0 details[open]')).to_have_count(1)
        expect(page.locator('#floor-0 table')).to_be_visible()
        no_overflow()
        expect(summary).to_be_focused()
        assert summary.evaluate("el => el.matches(':focus-visible') && parseFloat(getComputedStyle(el).outlineWidth) >= 2")
        assert summary.bounding_box()['height'] >= 44
        capture('detail', page.locator('#floor-0'))
        page.keyboard.press('Space')
        expect(page.locator('details[open]')).to_have_count(0)
        for row in rows:
            panel = page.locator('#floor-' + row['absolute_floor_requests'])
            for key in CATEGORIES:
                expect(panel.locator(f'[data-category={key}]')).to_have_text(row[key])
            summary = panel.locator('summary')
            summary.click()
            for key in SCENARIOS:
                expect(panel.locator(f'[data-scenario={key}]')).to_have_text(row[key])
            assert panel.locator('table').evaluate('el => el.scrollWidth <= el.clientWidth + 1')
            no_overflow()
            summary.click()
        expect(page.locator('details[open]')).to_have_count(0)
        receipt = {'viewport': [width, height], 'count_cells': 60, 'keyboard': 'PASS',
                   'overflow': 'PASS', 'screenshots': shots}
        if hosted:
            expect(page.locator('header')).to_contain_text('dated historical diagnostic · not a live feed')
            expect(page.get_by_role('link', name='Back to Dayflare atlas')).to_have_attribute('href', './')
            download_link = page.locator('#download-floor-sweep')
            expect(download_link).to_have_attribute('href', 'joint-floors-30-2026-12-08.csv')
            download_link.focus()
            page.keyboard.press('Shift+Tab')
            page.keyboard.press('Tab')
            expect(download_link).to_be_focused()
            assert download_link.evaluate("el => el.matches(':focus-visible')")
            no_overflow()
            with page.expect_download() as downloaded:
                page.keyboard.press('Enter')
            assert downloaded.value.suggested_filename == 'joint-floors-30-2026-12-08.csv'
            assert sha256(downloaded.value.path().read_bytes()).hexdigest() == SWEEP_PIN
            receipt['csv_download'] = 'PASS'
        assert not external and not errors
        return receipt
    finally:
        page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sweep', type=Path)
    parser.add_argument('html', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--historical-edition', action='store_true')
    args = parser.parse_args()
    if args.historical_edition:
        assert args.sweep.resolve() == args.html.resolve().with_name('joint-floors-30-2026-12-08.csv')
    assert sha256(args.sweep.read_bytes()).hexdigest() == SWEEP_PIN
    with args.sweep.open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    assert [int(r['absolute_floor_requests']) for r in rows] == [0, 25, 50, 100, 200]
    assert all(r['source_csv_sha256'] == SOURCE_PIN for r in rows)
    pin = sha256(args.html.read_bytes()).hexdigest()
    args.output.mkdir(parents=True, exist_ok=False)
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=str(args.html.resolve().parent)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f'http://127.0.0.1:{server.server_port}/{args.html.name}'
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                cases = [check(browser, url, rows, pin, args.output, w, h, args.historical_edition)
                         for w, h in ((320, 700), (390, 844), (1280, 900))]
            finally:
                browser.close()
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    receipt = {'scope': 'local HTTP historical diagnostic; not publication or visual approval',
               'source_sha256': SOURCE_PIN, 'sweep_sha256': SWEEP_PIN, 'html_sha256': pin, 'cases': cases}
    (args.output / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(receipt))


if __name__ == '__main__':
    main()
