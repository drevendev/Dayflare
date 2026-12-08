"""Exact pinned derived historical decisions, not a fresh raw-source replay.

Fixture holds only previously replayed weekly/omission totals. Its canonical report
digest is the accepted #421 digest; original source remains separately required.
"""
import csv
from fractions import Fraction
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
import json
from pathlib import Path
import sys
from threading import Thread
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools import m1_quiet_explained_reader as reader
from tools import m1_quiet_historical as historical
from tools import m1_quiet_weekday as weekday

DERIVED_SHA = "bcc81d325fc306d6052752210e08de107b201c8bf0284e75d62f43caa3589974"
REPORT_SHA = "5b8a2360e132b80e76e965a93f5631ed1c9275c52cc471cf7873e078af3c6a58"
# Full, Mon, Tue, Wed, Thu, Fri, Sat, Sun; five UTC-week sums per variant.
TOTALS = {
    "en-f1-season": [[259849,127140,50859,50068,137039],[215332,75546,42579,42538,128567],[239028,105327,43335,42685,128813],[243612,113148,43316,43110,129212],[242903,115214,43700,43006,128862],[244643,117168,44218,42836,123197],[241306,118292,44404,43577,120399],[132270,118145,43602,42656,63184]],
    "ru-f1": [[6322,4970,3632,3710,4475],[5235,3928,3029,3166,3979],[5556,4209,3057,3143,3967],[5654,4307,3108,3199,3944],[5604,4330,3141,3188,3955],[5530,4318,3166,3201,3800],[5396,4351,3158,3222,3747],[4957,4377,3133,3141,3458]],
    "en-olympics": [[2386530,3385705,3278751,701959,208139],[2272777,2867116,2811367,426956,169338],[2258156,2892255,2845685,572253,171905],[2176977,2917325,2857971,614676,176440],[2130580,2930572,2839923,636314,179031],[1896653,2909913,2821799,646723,182049],[1750658,2909209,2797016,656007,185321],[1833379,2887840,2698745,658825,184750]],
    "en-angband": [[593,525,414,482,530],[515,444,342,414,443],[516,439,346,412,443],[511,454,360,404,466],[490,461,345,423,470],[469,452,358,414,450],[521,446,369,408,466],[536,454,364,417,442]],
    "ru-angband": [[102,87,85,100,112],[87,70,70,83,97],[91,72,73,90,82],[86,78,75,81,95],[80,77,69,83,97],[85,77,75,90,99],[92,77,74,87,101],[91,71,74,86,101]],
}
PROFILES = historical.quiet.PROFILES
VARIANTS = ("full", *weekday.DAYS)


def oracle(w, days, profile):
    floor, q, r = profile
    # Scale independently to integers before converting exact signed margins.
    a, b, c, d, e = w
    peak = max(c, d)
    margins = (Fraction(7*min(a,b)-days*floor, 7),
               Fraction((a+b)*q-8*peak, 8),
               Fraction(e-peak), Fraction(8*e-(a+b)*r, 8))
    fails = [i for i, n in enumerate(margins) if n < 0 or (i == 2 and n == 0)]
    return margins, fails


def derived_report():
    rows = []
    for key, _, _ in historical.PANEL:
        variants = {}
        for variant, w in zip(VARIANTS, TOTALS[key], strict=True):
            days = 7 if variant == "full" else 6
            variants[variant] = {"counts": w, "matched": [list(p) for p in PROFILES if not oracle(w, days, p)[1]]}
        rows.append({"id": key, "variants": variants})
    report = dict(method=weekday.METHOD, profile_method=historical.quiet.VERSION,
                  observation_start="2024-07-22", observation_end="2024-08-25",
                  provenance="runtime_reported_not_independently_authenticated",
                  source_zip_sha256=weekday.ZIP_SHA, source_report_sha256=REPORT_SHA,
                  scope="Same weekday omitted in every week; six observed days; floor scaled by 6/7; no imputation, new observations, causal or lifecycle claim.",
                  rows=rows)
    assert sha256(historical.encode(report)).hexdigest() == DERIVED_SHA
    return report


def main():
    from playwright.sync_api import sync_playwright
    report = derived_report()
    titles = {key: title for key, _, title in historical.PANEL}
    languages = {key: project.split(".")[0] for key, project, _ in historical.PANEL}
    html = reader.render(report, PROFILES, titles, verified=True, languages=languages).encode()
    assert html == reader.render(report, PROFILES, titles, verified=True, languages=languages).encode()
    digest = sha256(html).hexdigest()
    # Existing default historical reader must remain byte-identical.
    assert digest == "f38f956b630dcbf5914404b8723a4bfc16158bc32f93a4df0b49f7ea6751c013"
    focused = reader.render(report, PROFILES, titles, verified=True,
                            languages=languages, matches_only=True).encode()
    assert focused == reader.render(report, PROFILES, titles, verified=True,
                                    languages=languages, matches_only=True).encode()
    focus_digest = sha256(focused).hexdigest()
    csv_rows = list(csv.DictReader(StringIO(weekday.render_csv(report, PROFILES, explain=True))))
    assert len(csv_rows) == 480
    csv_by_key = {(r["title_query_id"], r["variant"], int(r["full_week_floor"]),
                   int(r["quiet_max_numerator"]), int(r["recovery_min_numerator"])): r for r in csv_rows}
    assert len(csv_by_key) == 480
    expected = []
    for key in sorted(titles, key=lambda key: (key != "ru-f1", key)):
        for profile in sorted(PROFILES, key=lambda p: (p != (20, 3, 3), p)):
            for variant, w in zip(VARIANTS, TOTALS[key], strict=True):
                margins, fails = oracle(w, 7 if variant == "full" else 6, profile)
                row = csv_by_key[key, variant, *profile]
                assert [row[f"week{i}"] for i in range(1,6)] == list(map(str,w))
                assert [row[m+"_margin_requests"] for m in reader.MARGINS] == list(map(str,margins))
                assert row["failed_constraints"] == "|".join(reader.MARGINS[i] for i in fails)
                assert row["matched"] == str(int(not fails))
                expected.append(["Full week" if variant == "full" else "Omit "+variant,
                                 " · ".join(map(str,w)),
                                 *[str(n)+(" (fails)" if i in fails else "") for i,n in enumerate(margins)],
                                 "No match" if fails else "Match"])
    assert sum(row[-1] == "Match" for row in expected) == 18
    focus_expected = [row for i in range(0, len(expected), 8)
                      if any(row[-1] == "Match" for row in expected[i:i+8])
                      for row in expected[i:i+8]]
    assert len(focus_expected) == 48

    out = ROOT / "artifacts/m1-quiet-explained-reader-browser"
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_bytes(html)
    (out / "matching-profiles.html").write_bytes(focused)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(out)))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_port}"
    screenshots = {}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width in (320,390,1280):
                context = browser.new_context(viewport={"width":width,"height":844},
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
                response = page.goto(origin+"/index.html",wait_until="load")
                assert response.status == 200 and sha256(response.body()).hexdigest() == digest
                assert page.locator("tbody tr").count() == 480 and page.locator("table").count() == 60
                actual = page.locator("tbody tr").evaluate_all("(rows) => rows.map(r => [...r.cells].map(c => c.textContent))")
                assert actual == expected
                assert page.locator(".title > summary span[lang=ru]").count() == 2
                assert page.locator("caption span[lang=ru]").count() == 24
                assert page.locator("#margin-guide").is_visible()
                def geometry():
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                def shot(label):
                    path = out / f"{width}-{label}.png"
                    page.screenshot(path=str(path))
                    screenshots[path.name] = sha256(path.read_bytes()).hexdigest()
                geometry()
                shot("overview")
                page.locator("#margin-guide").scroll_into_view_if_needed()
                shot("formula-guide")
                page.keyboard.press("Tab")
                first = page.locator(".title > summary").first
                assert first.evaluate("e => e === document.activeElement")
                assert first.evaluate("e => getComputedStyle(e).outlineStyle !== 'none'")
                page.keyboard.press("Enter")
                assert page.locator(".title").first.get_attribute("open") is None
                page.keyboard.press("Enter")
                assert page.locator(".title").first.get_attribute("open") is not None
                page.keyboard.press("Tab")
                profile = page.locator(".title > details > summary").first
                assert profile.evaluate("e => e === document.activeElement")
                page.keyboard.press("Tab")
                region = page.locator(".scroll").first
                assert region.evaluate("e => e === document.activeElement")
                assert region.evaluate("e => getComputedStyle(e).outlineStyle !== 'none'")
                assert region.evaluate("e => getComputedStyle(e).overflowX === 'auto'")
                assert region.evaluate("e => e.getBoundingClientRect().right <= innerWidth + 1")
                region.scroll_into_view_if_needed()
                shot("table-focus")
                if width < 500:
                    assert region.evaluate("e => e.scrollWidth > e.clientWidth")
                    # Page scripts are disabled. Poll through the host-side DOM
                    # probe rather than an in-page requestAnimationFrame waiter.
                    assert region.evaluate("e => e === document.activeElement")
                    before = region.evaluate("e => e.scrollLeft")
                    page.keyboard.press("ArrowRight")
                    deadline = monotonic() + 3
                    after = region.evaluate("e => e.scrollLeft")
                    while after <= before and monotonic() < deadline:
                        sleep(0.05)
                        after = region.evaluate("e => e.scrollLeft")
                    print(f"{width}px keyboard scroll: {before} -> {after}; "
                          f"focused={region.evaluate('e => e === document.activeElement')}", flush=True)
                    shot("table-scrolled")
                    assert after > before, f"Native ArrowRight did not scroll: {before} -> {after}"
                    assert region.evaluate("e => e === document.activeElement")
                geometry()
                response = page.goto(origin+"/matching-profiles.html", wait_until="load")
                assert response.status == 200 and sha256(response.body()).hexdigest() == focus_digest
                assert page.locator("#focus-heading").is_visible()
                assert "6 of 60 title/profile groups shown" in page.locator("#focus-heading + p").inner_text()
                assert "2 of 5 title queries shown" in page.locator("#focus-heading + p").inner_text()
                assert page.locator(".title").count() == 2 and page.locator("table").count() == 6
                actual_focus = page.locator("tbody tr").evaluate_all("(rows) => rows.map(r => [...r.cells].map(c => c.textContent))")
                assert actual_focus == focus_expected
                geometry()
                page.locator("#focus-heading").scroll_into_view_if_needed()
                shot("matching-profiles")
                page.keyboard.press("Tab")
                first = page.locator(".title > summary").first
                assert first.evaluate("e => e === document.activeElement")
                assert first.evaluate("e => getComputedStyle(e).outlineStyle !== 'none'")
                page.keyboard.press("Enter")
                assert page.locator(".title").first.get_attribute("open") is None
                page.keyboard.press("Enter")
                assert page.locator(".title").first.get_attribute("open") is not None
                geometry()
                assert not foreign, foreign
                context.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    receipt = dict(scope="Pinned derived historical report, local HTTP Chromium, no original ZIP replay in CI, not deployed",
                   derived_sha256=DERIVED_SHA, original_zip_sha256=weekday.ZIP_SHA,
                   html_sha256=digest, scenarios=480, exact_margin_cells=1920, matches=18,
                   focus_html_sha256=focus_digest, focus_groups=6, focus_scenarios=48, screenshots=screenshots)
    (out / "receipt.json").write_text(json.dumps(receipt,indent=2)+"\n", encoding="utf-8")
    print("PASS 480 historical scenarios, 1920 margins, exact CSV parity, 320/390/1280 no-JS HTTP")


if __name__ == "__main__":
    main()
