"""Native HTTP Chromium acceptance of the retained real diagnostic, not deployment."""
from decimal import Decimal, localcontext
from fractions import Fraction
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
from threading import Thread

from playwright.sync_api import sync_playwright


def digest(raw):
    return sha256(raw).hexdigest()


def display(value):
    if value is None:
        return 'Unavailable'
    f = Fraction(value)
    with localcontext() as ctx:
        ctx.prec = 40
        return f'{Decimal(f.numerator) / Decimal(f.denominator):.4f}'


def main():
    root = Path(sys.argv[1]).resolve()
    receipt = json.loads((root / 'receipt.json').read_bytes())
    report = json.loads((root / 'report.json').read_bytes())
    assert receipt['atlas_sha256'] == report['source_html_sha256'] == digest((root / 'atlas.html').read_bytes())
    assert receipt['title_days_matched'] == receipt['aggregate_days_validated'] == 70
    assert len(receipt['sources']) == 4
    for source in receipt['sources']:
        raw = (root / source['file']).read_bytes()
        assert source['body_sha256'] == digest(raw) and source['body_bytes'] == len(raw)
    for name, pin in receipt['outputs'].items():
        assert digest((root / name).read_bytes()) == pin
    command = [sys.executable, '-m', 'tools.m1_edition_share', str(root / 'atlas.html'),
               '--en-aggregate', str(root / 'en-aggregate.json')]
    missing = json.loads(subprocess.check_output(command, timeout=20))
    (root / 'missing.html').write_bytes(subprocess.check_output(command + ['--html'], timeout=20))
    assert missing['editions']['en'] == report['editions']['en']
    for actual, expected in zip(missing['editions']['ru']['weeks'], report['editions']['ru']['weeks']):
        assert actual['title_views'] == expected['title_views']
        assert actual['edition_views'] is None and actual['per_million_exact'] is None
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=str(root)))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f'http://127.0.0.1:{server.server_port}'
    screenshots = {}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for width in (320, 390, 1280):
                for name, model in [('report.html', report), ('missing.html', missing)]:
                    context = browser.new_context(viewport={'width': width, 'height': 844},
                                                  java_script_enabled=False, reduced_motion='reduce')
                    unexpected = []
                    def local_only(route):
                        if route.request.url.startswith(origin + '/'):
                            route.continue_()
                        else:
                            unexpected.append(route.request.url)
                            route.abort()
                    context.route('**/*', local_only)
                    page = context.new_page()
                    page.set_default_timeout(10000)
                    response = page.goto(origin + '/' + name, wait_until='load')
                    assert response.status == 200 and response.body() == (root / name).read_bytes()
                    assert page.locator('h1').count() == 1
                    sections = page.locator('main > section')
                    assert sections.count() == 2
                    links = []
                    for i, (edition, data) in enumerate(model['editions'].items()):
                        section = sections.nth(i)
                        assert section.locator('h2 span').get_attribute('lang') == edition
                        assert section.locator('h2 span').inner_text() == data['title']
                        assert section.locator('thead th[scope=col]').count() == 4
                        rows = section.locator('tbody tr')
                        assert rows.count() == 5
                        for j, week in enumerate(data['weeks']):
                            row = rows.nth(j)
                            assert row.locator('th').inner_text() == week['start'] + ' to ' + week['end']
                            basis = week['edition_views']
                            assert row.locator('td .metric-value').all_inner_texts() == [f"{week['title_views']:,}",
                                'Unavailable' if basis is None else f'{basis:,}', display(week['per_million_exact'])]
                        links.extend([model['source'] + f"#detail-{edition}-wikipedia-{data['page_id']}",
                                      data['aggregate_endpoint']])
                    latest = page.locator('.latest-summary .latest-edition')
                    assert latest.count() == 2
                    for i, (edition, data) in enumerate(model['editions'].items()):
                        week = data['weeks'][-1]
                        assert latest.nth(i).inner_text() == (f"{edition.upper()}: {week['title_views']:,} title views · "
                                                            f"{display(week['per_million_exact'])} per million")
                    assert page.get_by_role('table').count() == 2
                    assert page.get_by_role('columnheader').count() == 8
                    assert page.evaluate('''() => [...document.querySelectorAll('.metric-value')].every(e => {
                        const range = document.createRange(); range.selectNodeContents(e);
                        const cell = e.closest('td').getBoundingClientRect();
                        const r = e.getBoundingClientRect();
                        return range.getClientRects().length === 1 && e.scrollWidth <= e.clientWidth + 1 &&
                            r.left >= cell.left - 1 && r.right <= cell.right + 1;
                    })''')
                    assert page.locator('.mobile-label').evaluate_all(
                        '(nodes) => nodes.every(e => (getComputedStyle(e).display !== "none") === (innerWidth <= 600))')
                    links.append('https://github.com/drevendev/Dayflare')
                    assert page.locator('a').evaluate_all('(nodes) => nodes.map(n => n.href)') == links
                    assert page.evaluate('''() => document.documentElement.scrollWidth <= innerWidth &&
                        [...document.querySelectorAll('section, table, td, th, code')].filter(e =>
                          innerWidth > 600 || !e.closest('thead')).every(e => {
                          const r = e.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth + 1 &&
                          (e.tagName === 'CODE' || e.scrollWidth <= e.clientWidth + 1);
                        })''')
                    def shot(label):
                        path = root / f'{width}-{name[:-5]}-{label}.png'
                        page.screenshot(path=str(path))
                        screenshots[path.name] = digest(path.read_bytes())
                    shot('overview')
                    for i, href in enumerate(links):
                        page.keyboard.press('Tab')
                        focus = page.locator(':focus')
                        assert focus.get_attribute('href') == href
                        assert focus.evaluate("e => getComputedStyle(e).outlineStyle !== 'none' && parseFloat(getComputedStyle(e).outlineWidth) >= 2")
                        if i in (0, 3):
                            shot(f'focus-{i}')
                    assert not unexpected, unexpected
                    context.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    (root / 'browser-receipt.json').write_text(json.dumps({'scope': 'local HTTP Chromium, no deployment',
        'source_receipt_sha256': digest((root / 'receipt.json').read_bytes()),
        'report_sha256': receipt['outputs']['report.html'], 'missing_sha256': digest((root / 'missing.html').read_bytes()),
        'screenshots': screenshots, 'widths': [320, 390, 1280], 'states': ['full', 'missing RU basis']}, indent=2) + '\n')
    print('PASS 320/390/1280, full and missing basis, exact table values, five keyboard links, no JS')


if __name__ == '__main__':
    main()
