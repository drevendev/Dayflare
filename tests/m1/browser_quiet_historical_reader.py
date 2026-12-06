"""Browser-check the pinned derived July/August 2024 report, not a raw-source replay.

The weekly oracle was independently reconciled against original Actions ZIP
15953741559 (reader.ZIP_SHA); no raw responses or expiring download in CI.
"""
import argparse
from fractions import Fraction
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Thread

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools import m1_quiet_historical as historical
from tools import m1_quiet_historical_reader as reader
from tools import m1_quiet_historical_visitor as visitor

OUT = ROOT / "artifacts/m1-quiet-historical-reader-browser"
HTML_SHA = "ca48f8506d4d9b8236d966e0ad78541e3089dd7f8ce1971f4532d87e85d51a8a"
ORACLE = {
    "en-f1-season": [259849, 127140, 50859, 50068, 137039],
    "ru-f1": [6322, 4970, 3632, 3710, 4475],
    "en-olympics": [2386530, 3385705, 3278751, 701959, 208139],
    "en-angband": [593, 525, 414, 482, 530],
    "ru-angband": [102, 87, 85, 100, 112],
}


def report():
    rows = [{"id": key, "project": project, "title": title, "weeks": ORACLE[key]}
            for key, project, title in historical.PANEL]
    profiles = []
    for floor in (20, 100):
        for q in (Fraction(1, 4), Fraction(1, 2), Fraction(3, 4)):
            for r in (Fraction(3, 4), Fraction(1)):
                eligible, quiet, matches = [], [], []
                for key, w in ORACLE.items():
                    ref = Fraction(sum(w[:2]), 2)
                    if min(w[:2]) >= floor:
                        eligible.append(key)
                        if max(w[2:4]) <= q * ref:
                            quiet.append(key)
                            if w[4] > max(w[2:4]) and w[4] >= r * ref:
                                matches.append(key)
                profiles.append({"floor_each_earlier_week": floor,
                                 "quiet_max_fraction": str(q), "recovery_min_fraction": str(r),
                                 "eligible": len(eligible), "quiet": len(quiet), "matches": matches})
    result = {"method": historical.METHOD, "profile_method": historical.quiet.VERSION,
              "scope": historical.SCOPE, "observation_start": "2024-07-22",
              "observation_end": "2024-08-25", "daily_observations": 175,
              "rows": rows, "profiles": profiles, "matched_title_queries": ["ru-f1"]}
    assert sha256(historical.encode(result)).hexdigest() == reader.REPORT_SHA
    assert historical.quiet.summarize(rows) == profiles
    return result


def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--visitor", action="store_true")
    args = parser.parse_args()
    out = OUT if not args.visitor else OUT.with_name("m1-quiet-historical-visitor-browser")

    derived = report()
    # Only the two exact displayed timestamps, not the original source receipt.
    display_receipt = {"sources": [{"requested_at": "2026-12-05T21:18:42.524723+00:00"},
                                  {"retrieved_at": "2026-12-05T21:18:51.333458+00:00"}]}
    html = reader.render(derived, receipt=display_receipt).encode("utf-8")
    assert html == reader.render(derived, receipt=display_receipt).encode("utf-8")
    assert sha256(html).hexdigest() == HTML_SHA
    html_sha = HTML_SHA
    if args.visitor:
        prepared = visitor.prepare(html)
        assert prepared == visitor.prepare(html)
        html, html_sha = prepared, visitor.VISITOR_SHA
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_bytes(html)
    server = ThreadingHTTPServer(("127.0.0.1", 0),
                                 partial(SimpleHTTPRequestHandler, directory=str(out)))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_port}"
    screenshots = {}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width in (320, 390, 1280):
                context = browser.new_context(viewport={"width": width, "height": 844},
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
                response = page.goto(origin + "/index.html", wait_until="load")
                assert response.status == 200 and sha256(response.body()).hexdigest() == html_sha
                assert page.locator("#quiet-outcome").inner_text() == (
                    "2 of 12 experimental profiles found a match. "
                    "1 of 5 selected title queries matched at least one profile.")
                assert page.locator(".card").count() == 5 and page.locator(".bar").count() == 25
                assert page.locator(".card").first.get_attribute("id") == "ru-f1"
                for row in derived["rows"]:
                    card = page.locator("#" + row["id"])
                    assert card.locator("h2 span").inner_text() == row["title"]
                    assert card.locator("h2 span").get_attribute("lang") == row["project"].split(".")[0]
                    assert [int(v.replace(",", "")) for v in card.locator(".bars strong").all_inner_texts()] == row["weeks"]
                table = page.locator("tbody tr")
                assert table.count() == 12
                for i, p in enumerate(derived["profiles"]):
                    cells = table.nth(i).locator("td").all_inner_texts()
                    assert cells == [str(p["floor_each_earlier_week"]), p["quiet_max_fraction"],
                                     p["recovery_min_fraction"], str(p["eligible"]), str(p["quiet"]),
                                     "Формула-1" if p["matches"] else "None"]
                assert page.locator('a[href="#ru-f1"]').count() == 2
                if args.visitor:
                    main_text = page.locator("main").inner_text()
                    assert "UNPUBLISHED" not in main_text
                    assert "both full-week matches survive six of seven" in main_text
                    assert "neither survives Sunday omission" in main_text
                    assert "not independent trials or probabilities" in main_text
                    assert "Durable retention not established here." in main_text
                    assert page.get_by_role("link", name="Wikimedia Analytics").count() == 1
                    assert page.get_by_role("link", name="Separate weekday sensitivity evidence").count() == 1
                assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth
                    && [...document.querySelectorAll('.card, .scroll, code')].every(e =>
                        e.getBoundingClientRect().left >= 0 && e.getBoundingClientRect().right <= innerWidth + 1)
                    && [...document.querySelectorAll('.bars li')].every(e => e.scrollWidth <= e.clientWidth)
                    && getComputedStyle(document.querySelector('.scroll')).overflowX === 'auto'""")
                def shot(label):
                    path = out / f"{width}-{label}.png"
                    page.screenshot(path=str(path))
                    screenshots[path.name] = sha256(path.read_bytes()).hexdigest()
                shot("overview")
                page.locator("#ru-f1").scroll_into_view_if_needed()
                shot("matched-history")
                page.keyboard.press("Tab")
                focus = page.locator(":focus")
                assert focus.get_attribute("aria-label") == "Profile results"
                assert focus.evaluate("e => getComputedStyle(e).outlineStyle !== 'none'")
                shot("profile-focus")
                page.keyboard.press("Tab")
                assert page.locator(":focus").get_attribute("href") == "#ru-f1"
                page.keyboard.press("Enter")
                page.wait_for_url(origin + "/index.html#ru-f1")
                assert page.locator("#ru-f1").is_visible()
                if args.visitor:
                    page.get_by_role("heading", name="Evidence and limits").scroll_into_view_if_needed()
                    shot("evidence")
                assert not foreign, foreign
                context.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    receipt = {"scope": "pinned derived report only, local HTTP Chromium, no deployment or raw-source replay",
               "report_sha256": reader.REPORT_SHA, "html_sha256": html_sha,
               "screenshots": screenshots, "weekly_totals": 25, "experimental_profiles": 12,
               "matched_profiles": 2, "matched_title_queries": 1}
    if args.visitor:
        receipt["scope"] = "hosted reader candidate, pinned preview copy adaptation, local HTTP Chromium, not deployed"
        receipt["preview_html_sha256"] = HTML_SHA
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print("PASS pinned derived historical reader: 25 weekly values, 12 profiles, 320/390/1280 no-JS HTTP")


if __name__ == "__main__":
    main()
