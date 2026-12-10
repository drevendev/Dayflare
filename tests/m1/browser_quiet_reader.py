"""Replay a pinned historical quiet/recovery diagnostic; local HTTP, no deployment."""
from fractions import Fraction
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

ROOT = Path(__file__).resolve().parents[2]
PIN = "6d93986a15cfed35e3f4e22d0a2903a869e2b4f3d06734d6c884bac16c873ce1"
ROUTE = "https://drevendev.github.io/Dayflare/dayflare-10-2026-12-01-signal.html"
OUT = ROOT / "artifacts/m1-quiet-reader-browser"
# Independent transcription of the exact dated reader's weekly totals, keyed by identity.
ORACLE = {
    "en-4444": [3464, 3283, 4278, 2979, 2997],
    "en-7021": [490, 569, 608, 561, 917],
    "en-316480": [431, 446, 479, 484, 474],
    "en-506291": [790, 894, 971, 734, 778],
    "en-758512": [810, 728, 800, 809, 726],
    "ru-125662": [760, 812, 940, 828, 760],
    "ru-267579": [72, 80, 75, 68, 52],
    "ru-1809884": [128, 99, 118, 121, 112],
    "ru-2019476": [92, 32, 62, 52, 48],
    "ru-2214990": [56, 49, 55, 62, 73],
}


def verify_json(report):
    assert report["method"] == "quiet-recovery-sensitivity-v1"
    assert report["source_html_sha256"] == PIN and report["source"] == ROUTE
    assert (report["observation_start"], report["observation_end"]) == ("2026-10-28", "2026-12-01")
    assert (report["title_histories"], report["daily_observations"]) == (10, 350)
    rows = report["rows"]
    assert len(rows) == 10
    assert {row["id"]: row["weeks"] for row in rows} == {
        "detail-" + key.replace("-", "-wikipedia-"): value for key, value in ORACLE.items()
    }
    profiles = report["profiles"]
    assert len(profiles) == 12
    for p, (floor, q, r) in zip(profiles, ((f, q, r) for f in (20, 100)
                                                    for q in (1, 2, 3) for r in (3, 4))):
        assert (p["floor_each_earlier_week"], Fraction(p["quiet_max_fraction"]),
                Fraction(p["recovery_min_fraction"])) == (floor, Fraction(q, 4), Fraction(r, 4))
        assert p["eligible"] == (10 if floor == 20 else 6)
        assert p["quiet"] == 0 and p["matches"] == []
    return rows, profiles


def cli(source, *args):
    return [sys.executable, "-m", "tools.m1_quiet_sensitivity", str(source), *args]


def synthetic_positive_fixture():
    # The renderer is real; these weekly totals and the source URL are fictional.
    sys.path.insert(0, str(ROOT))
    from tools import m1_quiet_sensitivity as quiet

    rows = [{"id": "detail-en-wikipedia-42", "title": "Same & title", "weeks": [100, 100, 30, 30, 100]},
            {"id": "detail-ru-wikipedia-42", "title": "Same & title", "weeks": [100, 100, 30, 30, 100]},
            {"id": "detail-en-wikipedia-43", "title": "Steady", "weeks": [100] * 5}]
    report = {"source": "https://example.invalid/synthetic-reader",
              "source_html_sha256": "0" * 64, "observation_start": "2026-11-02",
              "observation_end": "2026-12-06", "title_histories": 3,
              "daily_observations": 105, "rows": rows, "profiles": quiet.summarize(rows)}
    html = quiet.render(report)
    heading = "<h1>What would count as a return after quiet weeks?</h1>"
    assert html.count(heading) == 1
    # Label this retained test artifact before any apparent observation or source pin.
    return html.replace(heading, "<h1>SYNTHETIC TEST FIXTURE — quiet recovery</h1>"
                        "<p>Fictional weekly counts, dates, source URL and checksum; not Wikimedia evidence.</p>"
                        + heading.replace("h1", "h2"), 1).encode("utf-8")


def verify_positive_links(browser, origin, width, digest, screenshots):
    from playwright.sync_api import expect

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
    url = origin + "/synthetic-positive.html"
    try:
        for index, edition in enumerate(("en", "ru")):
            # A fresh document avoids same-document hash removal and stale tab focus.
            page = context.new_page()
            page.set_default_timeout(10000)
            response = page.goto(url, wait_until="load")
            assert response.status == 200 and sha256(response.body()).hexdigest() == digest
            assert "SYNTHETIC TEST FIXTURE" in page.locator("h1").inner_text()
            assert page.locator("#quiet-outcome").inner_text() == (
                "8 of 12 experimental profiles found a match. "
                "2 of 3 selected title histories matched at least one profile.")
            assert page.locator('a[href^="#quiet-"]').count() == 16
            assert page.locator('tr[id^="quiet-"]').count() == 2
            assert page.locator('a[href="#quiet-detail-en-wikipedia-43"]').count() == 0
            assert page.locator('#quiet-detail-en-wikipedia-43').count() == 0
            page.keyboard.press("Tab")
            assert page.locator(":focus").get_attribute("aria-label") == "Threshold table"
            for _ in range(index + 1):
                page.keyboard.press("Tab")
            target_id = "quiet-detail-" + edition + "-wikipedia-42"
            link = page.locator(":focus")
            assert link.get_attribute("href") == "#" + target_id
            assert link.inner_text() == "Same & title · " + edition.upper()
            assert link.evaluate("e => getComputedStyle(e).outlineStyle !== 'none'")
            path = OUT / f"{width}-synthetic-{edition}-link.png"
            page.screenshot(path=str(path))
            screenshots[path.name] = sha256(path.read_bytes()).hexdigest()
            page.keyboard.press("Enter")
            expect(page).to_have_url(url + "#" + target_id)
            row = page.locator("#" + target_id)
            expect(row).to_be_focused()
            assert row.locator("th span").get_attribute("lang") == edition
            assert row.locator("th").inner_text() == "Same & title · " + edition.upper()
            assert row.locator("td").all_inner_texts() == ["100", "100", "30", "30", "100"]
            assert row.evaluate("e => { const r = e.getBoundingClientRect(); "
                                "return r.top >= 0 && r.bottom <= innerHeight && "
                                "getComputedStyle(e).outlineStyle !== 'none'; }")
            assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
            path = OUT / f"{width}-synthetic-{edition}-target.png"
            page.screenshot(path=str(path))
            screenshots[path.name] = sha256(path.read_bytes()).hexdigest()
            page.close()
        assert not foreign, foreign
    finally:
        context.close()


def main():
    from playwright.sync_api import sync_playwright

    source = Path(sys.argv[1]).resolve()
    raw = source.read_bytes()
    assert sha256(raw).hexdigest() == PIN
    OUT.mkdir(parents=True, exist_ok=True)
    outputs = {}
    for name, options in (("quiet.json", ()), ("quiet.html", ("--html",))):
        command = cli(source, *options)
        result = subprocess.check_output(command, cwd=ROOT, timeout=20)
        assert result == subprocess.check_output(command, cwd=ROOT, timeout=20)
        (OUT / name).write_bytes(result)
        outputs[name] = sha256(result).hexdigest()
    positive = synthetic_positive_fixture()
    assert positive == synthetic_positive_fixture()
    (OUT / "synthetic-positive.html").write_bytes(positive)
    outputs["synthetic-positive.html"] = sha256(positive).hexdigest()
    rows, profiles = verify_json(json.loads((OUT / "quiet.json").read_bytes()))
    with TemporaryDirectory() as scratch:
        changed = Path(scratch) / "tampered.html"
        changed.write_bytes(raw + b"\n")
        rejection = subprocess.run(cli(changed), cwd=ROOT, capture_output=True, timeout=20)
        assert rejection.returncode != 0 and not rejection.stdout
        assert b"SHA-256 mismatch" in rejection.stderr
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(OUT)))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_port}"
    screenshots = {}
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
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
                response = page.goto(origin + "/quiet.html", wait_until="load")
                assert response.status == 200 and sha256(response.body()).hexdigest() == outputs["quiet.html"]
                assert page.locator("h1").count() == 1
                assert "Hypothetical profiles only" in page.locator("main").inner_text()
                assert "Historical, not live." in page.locator("main").inner_text()
                outcome = page.locator("#quiet-outcome")
                assert outcome.count() == 1 and outcome.is_visible()
                assert outcome.inner_text() == ("0 of 12 experimental profiles found a match. "
                                                "0 of 10 selected title histories matched at least one profile.")
                assert outcome.evaluate("e => e.getBoundingClientRect().bottom <= document.querySelector('main > section').getBoundingClientRect().top")
                assert page.locator('[aria-describedby="table-guide"]').count() == 2
                sections = page.locator("main > section")
                assert sections.count() == 2
                table = sections.nth(0).locator("tbody tr")
                assert table.count() == 12
                for i, p in enumerate(profiles):
                    cells = table.nth(i).locator("td").all_inner_texts()
                    assert cells == [str(p["floor_each_earlier_week"]), p["quiet_max_fraction"],
                                     p["recovery_min_fraction"], str(p["eligible"]), "0", "0"]
                table = sections.nth(1).locator("tbody tr")
                assert table.count() == 10
                for i, row in enumerate(rows):
                    tr = table.nth(i)
                    assert tr.locator("th a").get_attribute("href") == ROUTE + "#" + row["id"]
                    title = tr.locator("th a span")
                    assert title.get_attribute("lang") == row["id"].split("-")[1]
                    assert title.inner_text() == row["title"]
                    assert [int(v.replace(",", "")) for v in tr.locator("td").all_inner_texts()] == row["weeks"]
                assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth
                    && [...document.querySelectorAll('section, .scroll, code')].every(e =>
                        e.getBoundingClientRect().left >= 0 && e.getBoundingClientRect().right <= innerWidth + 1)
                    && [...document.querySelectorAll('.scroll')].every(e => getComputedStyle(e).overflowX === 'auto')""")
                def shot(label):
                    path = OUT / f"{width}-{label}.png"
                    page.screenshot(path=str(path))
                    screenshots[path.name] = sha256(path.read_bytes()).hexdigest()
                shot("overview")
                for label in ("Threshold table", "Weekly counts"):
                    page.keyboard.press("Tab")
                    focus = page.locator(":focus")
                    assert focus.get_attribute("aria-label") == label
                    assert focus.evaluate("e => getComputedStyle(e).outlineStyle !== 'none'")
                    if label == "Weekly counts":
                        shot("weekly-focus")
                for i, row in enumerate(rows):
                    page.keyboard.press("Tab")
                    focus = page.locator(":focus")
                    assert focus.get_attribute("href") == ROUTE + "#" + row["id"]
                    assert focus.evaluate("e => getComputedStyle(e).outlineStyle !== 'none'")
                    if i == 0:
                        shot("first-history-focus")
                page.keyboard.press("Tab")
                assert page.locator(":focus").get_attribute("href") == "https://github.com/drevendev/Dayflare"
                assert not foreign, foreign
                context.close()
                verify_positive_links(browser, origin, width, outputs["synthetic-positive.html"], screenshots)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    receipt = {"scope": "immutable Git input, local HTTP Chromium, no deployment",
               "source_sha256": PIN, "outputs": outputs, "screenshots": screenshots,
               "histories": 10, "observations": 350, "weekly_totals": 50,
               "experimental_profiles": 12, "matched_profiles": 0,
               "synthetic_positive": {"histories": 3, "matched_histories": 2,
                                      "matched_profiles": 8, "internal_links": 16,
                                      "keyboard_fragment_focus": [320, 390, 1280]}}
    (OUT / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print("PASS pinned quiet diagnostic: deterministic CLI JSON/HTML, 50 weekly totals, 12 profiles, tamper rejection, 320/390/1280 no-JS keyboard and tables; synthetic positive EN/RU fragment focus")


if __name__ == "__main__":
    main()
