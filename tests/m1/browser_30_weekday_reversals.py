"""Exact #501 historical reader acceptance in the existing read-only CI lane.

No Wikimedia calls, publication or independent visual approval. CSV and HTML
must reproduce the previously accepted bytes, not a synthetic substitute.
"""
import argparse
import csv
from fractions import Fraction
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading

from playwright.sync_api import expect, sync_playwright


CSV_PIN = "cc8e89f898de942e09678c762c9ea415b0dba211de7de455e842ef9a00bb9b0f"
HTML_PIN = "7f18c1b5efdfc5ac8646eecf839bba2b96c28fae6b0ac529793d0237128ac752"
METRICS = {"median": "Prior four-week median", "previous_week": "Previous week"}
DAYS = ("none", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def expectations(source):
    assert sha256(source.read_bytes()).hexdigest() == CSV_PIN
    data = {}
    with source.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            identity = (row["title"], row["project_page_id"] + " · " + row["subject"])
            cell = (row["metric"], row["omitted_utc_weekday"])
            grid = data.setdefault(identity, {})
            assert cell not in grid
            a, b = Fraction(row["earlier_delta"]), Fraction(row["later_delta"])
            status = "opposite" if a * b < 0 else "zero transition" if (a == 0) != (b == 0) else "same"
            assert row["status"].replace("_", " ") == status
            grid[cell] = [cell[1] if cell[1] != "none" else "None (7 days)", str(a), str(b), status]
    assert len(data) == 30
    assert all(set(grid) == {(m, d) for m in METRICS for d in DAYS} for grid in data.values())
    result = {}
    for identity, grid in data.items():
        panels = []
        for metric, title in METRICS.items():
            full = grid[metric, "none"][-1] == "opposite"
            n = sum(grid[metric, day][-1] == "opposite" for day in DAYS[1:])
            label = ("Stable across omissions" if n == 7 else "Sensitive to omission") if full else (
                "Omission-only reversal" if n else "No strict reversal")
            panels.append({"summary": f"{title}: {label} ({n}/7 omissions)",
                           "caption": f"{title} — exact signed request differences",
                           "rows": [grid[metric, day] for day in DAYS]})
        result[identity] = panels
    return result


def no_overflow(page):
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


def focus_caption_clearance(summary, table):
    """The visible focus outline must not paint over the open table caption."""
    expect(summary).to_be_focused()
    geometry = table.evaluate("""table => {
        const summary = table.previousElementSibling;
        const style = getComputedStyle(summary);
        const outline = parseFloat(style.outlineWidth);
        const offset = parseFloat(style.outlineOffset);
        return {
            focusVisible: summary.matches(':focus-visible'),
            outlineWidth: outline,
            clearance: table.caption.getBoundingClientRect().top -
                summary.getBoundingClientRect().bottom - outline - offset
        };
    }""")
    assert geometry["focusVisible"] and geometry["outlineWidth"] >= 2, geometry
    assert geometry["clearance"] >= 1, geometry
    return geometry["clearance"]


def check(browser, url, expected, output, width, height):
    page = browser.new_page(viewport={"width": width, "height": height},
                            java_script_enabled=False, reduced_motion="reduce")
    external = []
    errors = []
    def route(request_route):
        if request_route.request.url.startswith(url.rsplit("/", 1)[0] + "/"):
            request_route.continue_()
        else:
            external.append(request_route.request.url)
            request_route.abort()
    page.route("**/*", route)
    page.on("pageerror", lambda error: errors.append(str(error)))
    shots = []
    def capture(name, locator=None):
        path = output / f"weekday-{width}-{name}.png"
        target = locator if locator is not None else page
        target.screenshot(path=str(path), animations="disabled")
        shots.append({"path": path.name, "sha256": sha256(path.read_bytes()).hexdigest()})
    try:
        response = page.goto(url, wait_until="load")
        assert response is not None and response.ok
        assert response.headers["content-type"].startswith("text/html")
        assert sha256(response.body()).hexdigest() == HTML_PIN
        expect(page.locator("article")).to_have_count(30)
        expect(page.locator("article details")).to_have_count(60)
        expect(page.locator("article details[open]")).to_have_count(0)
        expect(page.locator("article tbody tr")).to_have_count(480)
        expect(page.locator(".tile .number")).to_have_text(["10 / 14", "8 / 13"])
        expect(page.locator(".tile").nth(0)).to_contain_text("4 sensitive · 5 omission-only")
        expect(page.locator(".tile").nth(1)).to_contain_text("5 sensitive · 7 omission-only")
        expect(page.locator("main")).to_contain_text("The windows share 18 days; they are not independent samples.")
        expect(page.locator("main")).to_contain_text("Not a public deployment.")
        actual = page.locator("article").evaluate_all("""articles => articles.map(a => ({
            title: a.querySelector('h2').textContent,
            identity: a.querySelector('p').textContent,
            panels: [...a.querySelectorAll('details')].map(d => ({
                summary: d.querySelector('summary').textContent,
                caption: d.querySelector('caption').textContent,
                rows: [...d.querySelectorAll('tbody tr')].map(r =>
                    [...r.cells].map(c => c.textContent))
            }))
        }))""")
        assert len({(a["title"], a["identity"]) for a in actual}) == 30
        for article in actual:
            assert article["panels"] == expected[article["title"], article["identity"]]
        no_overflow(page)
        capture("overview")
        summaries = page.locator("article summary")
        first, second, last = summaries.first, summaries.nth(1), summaries.last
        page.keyboard.press("Tab")
        expect(first).to_be_focused()
        assert first.evaluate("el => el.matches(':focus-visible') && parseFloat(getComputedStyle(el).outlineWidth) >= 2")
        assert first.bounding_box()["height"] >= 44
        capture("keyboard")
        page.keyboard.press("Enter")
        expect(page.locator("article details").first).to_have_attribute("open", "")
        first_table = page.locator("article table").first
        expect(first_table).to_be_visible()
        assert first_table.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        no_overflow(page)
        first_clearance = focus_caption_clearance(first, first_table)
        capture("exact-table", first_table)
        capture("focused-open-card", page.locator("article").first)
        page.keyboard.press("Space")
        expect(page.locator("article details[open]")).to_have_count(0)
        page.keyboard.press("Tab")
        expect(second).to_be_focused()
        page.keyboard.press("Enter")
        second_table = page.locator("article table").nth(1)
        expect(second_table).to_be_visible()
        second_clearance = focus_caption_clearance(second, second_table)
        no_overflow(page)
        last.scroll_into_view_if_needed()
        assert last.bounding_box()["height"] >= 44
        last.click()
        expect(page.locator("article table").last).to_be_visible()
        no_overflow(page)
        assert page.locator("article table").last.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        capture("last-table", page.locator("article table").last)
        assert not external and not errors
        return {"viewport": [width, height], "javascript": False, "histories": 30,
                "disclosures": 60, "rows": 480, "signed_values": 960,
                "keyboard": "PASS", "overflow": "PASS", "foreign_requests": external,
                "focus_caption_clearance_px": [first_clearance, second_clearance],
                "screenshots": shots}
    finally:
        page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("html", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    assert sha256(args.html.read_bytes()).hexdigest() == HTML_PIN
    expected = expectations(args.csv)
    args.output.mkdir(parents=True, exist_ok=False)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(args.html.resolve().parent)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/{args.html.name}"
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                cases = [check(browser, url, expected, args.output, w, h)
                         for w, h in ((320, 700), (390, 844), (1280, 900))]
            finally:
                browser.close()
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    receipt = {"scope": "exact historical offline reader via local HTTP; not publication or visual approval",
               "csv_sha256": CSV_PIN, "html_sha256": HTML_PIN, "cases": cases}
    (args.output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
