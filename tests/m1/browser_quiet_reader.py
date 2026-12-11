"""Replay a pinned historical quiet/recovery diagnostic; local HTTP, no deployment."""
import argparse
import csv
from fractions import Fraction
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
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

# Independent integer extraction from immutable Dec 3 reader blob
# 936ba2f16cde0a6a24e2be33531d54e7c886a6cd, 350 dated observations.
DEC03_ORACLE = {
    "en-23579": [3425, 3434, 3429, 3084, 3291],
    "en-333987": [8750, 8499, 8621, 8334, 9221],
    "en-48193": [3580, 3755, 3812, 3564, 3914],
    "en-6644": [3596, 3384, 3217, 3493, 5915],
    "en-7239234": [2226, 2851, 2616, 2257, 2280],
    "ru-1016844": [231, 264, 226, 280, 244],
    "ru-149670": [546, 521, 502, 593, 645],
    "ru-36225": [6996, 5336, 4989, 5317, 6055],
    "ru-7817": [791, 959, 926, 783, 891],
    "ru-83471": [464, 465, 449, 411, 593],
}
NOV23_ORACLE = {
    "en-10011": [5725, 5496, 4839, 5138, 4370],
    "en-21489": [1393, 1411, 1228, 1586, 1344],
    "en-34526": [2193, 2310, 2824, 2155, 2216],
    "en-52642": [2301, 2359, 2799, 1985, 1974],
    "en-63136": [4166, 3725, 3868, 4073, 3778],
    "en-72839": [2657, 4702, 2376, 7816, 6031],
    "en-262723": [2510, 2015, 2544, 2535, 2378],
    "en-488005": [920, 733, 908, 823, 808],
    "en-703297": [983, 878, 797, 793, 739],
    "en-17880813": [55, 46, 60, 37, 37],
    "ru-24522": [215, 241, 151, 182, 198],
    "ru-72002": [127, 112, 87, 90, 84],
    "ru-128613": [797, 854, 706, 734, 768],
    "ru-143474": [221, 206, 169, 203, 188],
    "ru-280643": [112, 81, 96, 89, 82],
    "ru-787715": [309, 338, 336, 272, 296],
    "ru-1822889": [137, 253, 160, 144, 131],
    "ru-1919610": [347, 304, 274, 268, 341],
    "ru-5601656": [44, 22, 38, 30, 36],
}
PANELS = {
    "dec1-signal": (PIN, ROUTE, OUT, ORACLE, ("2026-10-28", "2026-12-01"), 6),
    "dec03": ("9fd5941e1f2d87fb45be55ecfb0a66038e1db3ba721a721a7c6047747392285c",
              "https://drevendev.github.io/Dayflare/dayflare-10-2026-12-03.html",
              ROOT / "artifacts/m1-dec03-quiet-reader-browser", DEC03_ORACLE,
              ("2026-10-30", "2026-12-03"), 10),
    "nov23-niche": ("8045f27d478ee096adac09db35d35f767b45699aaf009483a206d4d617ef1d64",
                    "https://drevendev.github.io/Dayflare/dayflare-19-2026-11-23-summary.html",
                    ROOT / "artifacts/m1-nov23-quiet-reader-browser", NOV23_ORACLE,
                    ("2026-10-20", "2026-11-23"), 16),
}


def verify_json(report, panel="dec1-signal"):
    pin, route, _, oracle, dates, high_floor_count = PANELS[panel]
    assert report["method"] == "quiet-recovery-sensitivity-v1"
    assert report["source_html_sha256"] == pin and report["source"] == route
    assert (report["observation_start"], report["observation_end"]) == dates
    histories = len(oracle)
    assert (report["title_histories"], report["daily_observations"]) == (histories, histories * 35)
    rows = report["rows"]
    assert len(rows) == histories
    assert {row["id"]: row["weeks"] for row in rows} == {
        "detail-" + key.replace("-", "-wikipedia-"): value for key, value in oracle.items()
    }
    profiles = report["profiles"]
    assert len(profiles) == 12
    for p, (floor, q, r) in zip(profiles, ((f, q, r) for f in (20, 100)
                                                    for q in (1, 2, 3) for r in (3, 4))):
        assert (p["floor_each_earlier_week"], Fraction(p["quiet_max_fraction"]),
                Fraction(p["recovery_min_fraction"])) == (floor, Fraction(q, 4), Fraction(r, 4))
        assert p["eligible"] == (histories if floor == 20 else high_floor_count)
        assert p["quiet"] == 0 and p["matches"] == []
    return rows, profiles


def verify_explained_csv(raw, report):
    metadata = ("method", "source", "source_html_sha256", "observation_start", "observation_end", "scope")
    margin_fields = ("earlier_activity_margin_requests", "quiet_ceiling_margin_requests",
                     "strict_increase_margin_requests", "recovery_floor_margin_requests")
    names = ("earlier_activity", "quiet_ceiling", "strict_increase", "recovery_floor")
    columns = [*metadata, "local_title_id", *(f"week{i}" for i in range(1, 6)),
               "floor_each_earlier_week", "quiet_max_fraction", "recovery_min_fraction", "matched",
               *margin_fields, "failed_constraints"]
    reader = csv.DictReader(StringIO(raw.decode("utf-8")))
    assert reader.fieldnames == columns
    records = list(reader)
    expected = []
    for row in report["rows"]:
        a, b, c, d, e = row["weeks"]
        peak = max(c, d)
        for profile in report["profiles"]:
            floor = profile["floor_each_earlier_week"]
            q = int(Fraction(profile["quiet_max_fraction"]) * 4)
            r = int(Fraction(profile["recovery_min_fraction"]) * 4)
            # Independent integer-scaled oracle (eight times each exact margin).
            scaled = (8 * (min(a, b) - floor), (a + b) * q - 8 * peak,
                      8 * (e - peak), 8 * e - (a + b) * r)
            failed = [name for i, (name, value) in enumerate(zip(names, scaled))
                      if value < 0 or (i == 2 and value == 0)]
            matched = row["id"] in profile["matches"]
            assert matched == (not failed)
            values = [*(report[key] for key in metadata), row["id"], *row["weeks"], floor,
                      profile["quiet_max_fraction"], profile["recovery_min_fraction"], int(matched),
                      *(Fraction(value, 8) for value in scaled), "|".join(failed)]
            expected.append(dict(zip(columns, map(str, values))))
    assert len(records) == len(expected) == len(report["rows"]) * 12
    assert records == expected


def cli(source, *args, panel="dec1-signal"):
    options = () if panel == "dec1-signal" else ("--panel", panel)
    return [sys.executable, "-m", "tools.m1_quiet_sensitivity", str(source), *options, *args]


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
            assert row.locator("th").inner_text().splitlines()[0] == "Same & title · " + edition.upper()
            assert row.locator(".gate-summary").inner_text() == "Activity 12/12 · Quiet 8/12 · Match 8/12"
            assert page.locator("main > section").nth(1).locator("tbody tr").nth(2).locator(".gate-summary").inner_text() == "Activity 12/12 · Quiet 0/12 · Match 0/12"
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

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--panel", choices=tuple(PANELS), default="dec1-signal")
    args = parser.parse_args()
    panel = args.panel
    pin, route, out, oracle, dates, _ = PANELS[panel]
    histories = len(oracle)
    source = args.source.resolve()
    raw = source.read_bytes()
    assert sha256(raw).hexdigest() == pin
    out.mkdir(parents=True, exist_ok=True)
    outputs = {}
    for name, options in (("quiet.json", ()), ("quiet.html", ("--html",)),
                          ("quiet-explained.csv", ("--explained-csv",))):
        command = cli(source, *options, panel=panel)
        result = subprocess.check_output(command, cwd=ROOT, timeout=20)
        assert result == subprocess.check_output(command, cwd=ROOT, timeout=20)
        (out / name).write_bytes(result)
        outputs[name] = sha256(result).hexdigest()
    if panel == "dec1-signal":
        positive = synthetic_positive_fixture()
        assert positive == synthetic_positive_fixture()
        (out / "synthetic-positive.html").write_bytes(positive)
        outputs["synthetic-positive.html"] = sha256(positive).hexdigest()
    report = json.loads((out / "quiet.json").read_bytes())
    rows, profiles = verify_json(report, panel)
    verify_explained_csv((out / "quiet-explained.csv").read_bytes(), report)
    with TemporaryDirectory() as scratch:
        changed = Path(scratch) / "tampered.html"
        changed.write_bytes(raw + b"\n")
        for options in ((), ("--explained-csv",)):
            rejection = subprocess.run(cli(changed, *options, panel=panel), cwd=ROOT, capture_output=True, timeout=20)
            assert rejection.returncode == 2 and not rejection.stdout
            assert b"SHA-256 mismatch" in rejection.stderr
    incompatible = subprocess.run(cli(source, "--html", "--explained-csv", panel=panel),
                                  cwd=ROOT, capture_output=True, timeout=20)
    assert incompatible.returncode == 2 and not incompatible.stdout
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(out)))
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
                assert f"{dates[0]} – {dates[1]} UTC · {histories} selected EN/RU title histories · {histories * 35} daily request counts." in page.locator("main").inner_text()
                outcome = page.locator("#quiet-outcome")
                assert outcome.count() == 1 and outcome.is_visible()
                assert outcome.inner_text() == ("0 of 12 experimental profiles found a match. "
                                                f"0 of {histories} selected title histories matched at least one profile.")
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
                assert table.count() == histories
                for i, row in enumerate(rows):
                    tr = table.nth(i)
                    assert tr.locator("th a").get_attribute("href") == route + "#" + row["id"]
                    title = tr.locator("th a span")
                    assert title.get_attribute("lang") == row["id"].split("-")[1]
                    assert title.inner_text() == row["title"]
                    assert [int(v.replace(",", "")) for v in tr.locator("td").all_inner_texts()] == row["weeks"]
                    activity = 6 * sum(min(row["weeks"][:2]) >= floor for floor in (20, 100))
                    summary = tr.locator(".gate-summary")
                    assert summary.inner_text() == f"Activity {activity}/12 · Quiet 0/12 · Match 0/12"
                    assert summary.evaluate("e => getComputedStyle(e).display === 'block' && e.scrollWidth <= e.clientWidth + 1")
                assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth
                    && [...document.querySelectorAll('section, .scroll, code')].every(e =>
                        e.getBoundingClientRect().left >= 0 && e.getBoundingClientRect().right <= innerWidth + 1)
                    && [...document.querySelectorAll('.scroll')].every(e => getComputedStyle(e).overflowX === 'auto')""")
                def shot(label):
                    path = out / f"{width}-{label}.png"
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
                    assert focus.get_attribute("href") == route + "#" + row["id"]
                    assert focus.evaluate("e => getComputedStyle(e).outlineStyle !== 'none'")
                    if i == 0:
                        shot("first-history-focus")
                page.keyboard.press("Tab")
                assert page.locator(":focus").get_attribute("href") == "https://github.com/drevendev/Dayflare"
                assert not foreign, foreign
                context.close()
                if panel == "dec1-signal":
                    verify_positive_links(browser, origin, width, outputs["synthetic-positive.html"], screenshots)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    receipt = {"scope": "immutable Git input, local HTTP Chromium, no deployment",
               "source_sha256": pin, "outputs": outputs, "screenshots": screenshots,
               "histories": histories, "observations": histories * 35, "weekly_totals": histories * 5,
               "experimental_profiles": 12, "matched_profiles": 0,
               "explained_csv_rows": histories * 12}
    if panel == "dec1-signal":
        receipt["synthetic_positive"] = {"histories": 3, "matched_histories": 2,
                                         "matched_profiles": 8, "internal_links": 16,
                                         "keyboard_fragment_focus": [320, 390, 1280]}
    else:
        receipt["panel"] = panel
        receipt["observation_window"] = list(dates)
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"PASS pinned quiet diagnostic: {panel}, deterministic CLI JSON/HTML/CSV, "
          f"{histories * 12} exact CSV rows, {histories * 5} weekly totals, 12 profiles, "
          "tamper rejection, 320/390/1280 no-JS keyboard and tables"
          + ("; synthetic positive EN/RU fragment focus" if panel == "dec1-signal" else ""))


if __name__ == "__main__":
    main()
