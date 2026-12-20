"""Native browser regression: synthetic fixtures or one exact pinned historical comparison."""
import argparse
import csv
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
import json
from pathlib import Path
import sys
from threading import Thread

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from test_m1_30_window_compare import fixture
from tools.m1_30_window_compare import render_comparison
from tools.m1_30_window_reader import render_html

# 52 synthetic consecutive days, both 35-day windows share 18 days.
PATTERNS = (
    (10, 10, 10, 10, 10, 10, 10, 50),  # both
    (10, 10, 10, 10, 10, 50, 50, 50),  # median only
    (10, 10, 10, 10, 50, 50, 50, 50),  # previous only
    (10, 10, 10, 10, 10, 10, 10, 10),  # neither
)
GROUPS = {"both": ("1", "1"), "median": ("1", "0"),
          "previous": ("0", "1"), "neither": ("0", "0")}
FIELDS = ("last_week", "median_delta", "previous_week_delta")


def make_comparison(mixed):
    earlier, later = fixture(0), fixture(17)
    for offset, candidate in ((0, earlier[0]), (17, later[0])):
        for index, series in enumerate(candidate["series"]):
            series["title"] = f"Synthetic example {index + 1} — " + "Длинное название " * 3
            pattern = PATTERNS[index % 4 if mixed else 3]
            for i, day in enumerate(series["daily"]):
                day["views"] = pattern[(offset + i) // 7]
    return render_comparison(earlier, later, "1" * 64, "2" * 64)


def main():
    from playwright.sync_api import sync_playwright
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--historical-csv", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    historical = args.historical_csv is not None
    if historical != (args.output is not None):
        parser.error("--historical-csv and --output must be supplied together")
    out = args.output if historical else ROOT / "artifacts/m1-30-window-reader-synthetic"
    out.mkdir(parents=True, exist_ok=True)
    cases = {}
    fixtures = (("historical", None),) if historical else (("mixed", True), ("empty-groups", False))
    for case, mixed in fixtures:
        raw = args.historical_csv.read_bytes() if historical else make_comparison(mixed)
        if historical:
            assert sha256(raw).hexdigest() == "4f6399a4760aa4a1b621fa3445390f5ed03c61b49e45c9fa4764fc4bc471e1ce"
        rows = list(csv.DictReader(StringIO(raw.decode("utf-8"))))
        assert len(rows) == 30
        expected = {key: [r for r in rows if
                         (r["median_sign_changed"], r["previous_week_sign_changed"]) == pair]
                    for key, pair in GROUPS.items()}
        assert [len(v) for v in expected.values()] == ([8, 6, 5, 11] if historical else ([8, 8, 7, 7] if mixed else [0, 0, 0, 30]))
        html = render_html(raw)
        assert html == render_html(raw)
        if historical:
            assert sha256(html).hexdigest() == "08e18e748487ac8d9d5776a1ed43d0a18fdd4d9e5434488b5f37d7e438eb6d0b"
            assert b"Historical offline comparison" in html
        else:
            assert b"Synthetic or unverified comparison" in html
        (out / f"{case}.html").write_bytes(html)
        (out / f"{case}.csv").write_bytes(raw)
        cases[case] = (expected, sha256(html).hexdigest(), sha256(raw).hexdigest())

    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(out)))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_port}"
    screenshots = {}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for case, (expected, digest, csv_digest) in cases.items():
                for width in (320, 390, 1280):
                    height = 700 if width == 320 else 844
                    context = browser.new_context(viewport={"width": width, "height": height},
                                                  java_script_enabled=False, reduced_motion="reduce")
                    foreign = []
                    def local_only(route):
                        if route.request.url.startswith(origin + "/"):
                            route.continue_()
                        else:
                            foreign.append(route.request.url)
                            route.abort()
                    context.route("**/*", local_only)
                    page = context.new_page()
                    page.set_default_timeout(10000)
                    url = ""
                    load_count = 0
                    def load():
                        nonlocal url, load_count
                        load_count += 1
                        # Distinct query forces a document navigation after a fragment jump.
                        url = f"{origin}/{case}.html?visit={load_count}"
                        response = page.goto(url, wait_until="load")
                        assert response.status == 200 and sha256(response.body()).hexdigest() == digest
                    def shot(label):
                        path = out / f"{case}-{width}-{label}.png"
                        page.screenshot(path=str(path))
                        screenshots[path.name] = sha256(path.read_bytes()).hexdigest()
                    def geometry():
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                        assert page.locator("article, table, nav a").evaluate_all(
                            "(els) => els.every(e => e.getBoundingClientRect().right <= innerWidth + 1 && e.scrollWidth <= e.clientWidth + 1)")
                    def focused(link):
                        assert link.evaluate("e => e === document.activeElement")
                        assert link.evaluate("e => getComputedStyle(e).outlineStyle !== 'none' && parseFloat(getComputedStyle(e).outlineWidth) >= 2")
                    load()
                    assert page.locator("article").count() == 30
                    assert page.get_by_text(csv_digest, exact=True).count() == 1
                    status = "Historical offline comparison — not published" if historical else "Synthetic or unverified comparison — not observations"
                    assert page.get_by_text(status, exact=True).is_visible()
                    for key, rows in expected.items():
                        group = page.locator(f"#{key}")
                        assert group.locator("article").count() == len(rows)
                        if not rows:
                            assert group.get_by_text("No matching histories.", exact=True).is_visible()
                        for card, row in zip(group.locator("article").all(), rows, strict=True):
                            assert card.locator("h3").text_content() == row["title"]
                            assert card.locator("p.muted").first.text_content() == f'{row["project_page_id"]} · {row["subject"]}'
                            assert card.locator("p.muted").last.text_content() == f'Shared days: {row["overlap_days"]} · Shared requests: {row["overlap_requests"]}'
                            values = card.locator("tbody td").all_text_contents()
                            assert values == [row[f"{side}_{field}"] for field in FIELDS for side in ("earlier", "later")]
                    geometry()
                    first_action = page.locator("nav a").first
                    first_rect = first_action.evaluate("""e => {
                        const r = e.getBoundingClientRect();
                        return {top: r.top, bottom: r.bottom, height: r.height,
                                left: r.left, right: r.right, width: r.width,
                                viewportWidth: innerWidth, viewportHeight: innerHeight,
                                scrollY: scrollY, devicePixelRatio: devicePixelRatio};
                    }""")
                    print(json.dumps({"case": case, "requested_width": width,
                                      "first_action": first_rect}, sort_keys=True), flush=True)
                    shot("overview")
                    assert first_rect["top"] >= 0 and first_rect["bottom"] <= first_rect["viewportHeight"] and first_rect["height"] >= 44, f"first discovery action must fit in the initial viewport: {first_rect}"
                    if width == 1280:
                        assert page.locator("nav a").evaluate_all("(els) => els.length===4 && els.every(e=>Math.abs(e.getBoundingClientRect().top-els[0].getBoundingClientRect().top)<=1)")
                    for i, key in enumerate(GROUPS):
                        # Start from a fresh document for deterministic native Tab order.
                        load()
                        link = page.locator(f'nav a[href="#{key}"]')
                        for _ in range(i + 1):
                            page.keyboard.press("Tab")
                        focused(link)
                        shot(f"{key}-focus")
                        page.keyboard.press("Enter")
                        page.wait_for_url(url + "#" + key)
                        geometry()
                        shot(f"{key}-section")
                        page.keyboard.press("Tab")
                        back = page.locator(f'#{key} a[href="#summary"]')
                        focused(back)
                        page.keyboard.press("Enter")
                        page.wait_for_url(url + "#summary")
                        geometry()
                    assert not foreign
                    context.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    receipt = {"scope": ("exact pinned historical comparison; not public deployment" if historical else
                         "synthetic renderer and visitor regression only; not real archive or publication acceptance"),
               "viewports": [320, 390, 1280], "viewport_heights": [700, 844, 844], "javascript": False,
               "cases": {k: {"html_sha256": v[1], "csv_sha256": v[2],
                             "groups": {g: len(rows) for g, rows in v[0].items()}}
                         for k, v in cases.items()},
               "screenshots_sha256": screenshots}
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
