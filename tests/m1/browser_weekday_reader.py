"""Full immutable reader replay and native HTTP diagnostic acceptance; no deployment."""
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

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
PIN = "179dca0d55b4cdb58cdbd5d3c1f8a01b74f3763889bbad34a3c6f5da0a8e3c63"
ROUTE = "https://drevendev.github.io/Dayflare/dayflare-10-2026-11-28.html"
OUT = ROOT / "artifacts/m1-weekday-reader-browser"
WEEKDAYS = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
# Independent JS extraction of the immutable gh-pages reader: twice the exact
# median and adjacent deltas, original followed by Sunday through Saturday.
# Neither the production parser nor its formula generates this oracle.
ORACLE = {
    "en-6644": [(4488,4634),(4589,4570),(4289,4362),(4516,4652),(4217,4480),(4555,4752),(1106,1098),(3652,3890)],
    "en-23579": [(-705,-604),(-583,-538),(-587,-552),(-658,-530),(-662,-564),(-596,-254),(-512,-494),(-755,-692)],
    "en-48193": [(70,188),(23,122),(75,114),(241,408),(261,462),(-8,82),(-79,-42),(-93,-18)],
    "en-333987": [(350,1118),(365,1456),(331,1046),(153,730),(119,712),(302,1194),(310,912),(335,658)],
    "en-7239234": [(-372,-476),(-391,-528),(-316,-420),(-319,-370),(-166,-198),(-276,-352),(-384,-474),(-380,-514)],
    "ru-7817": [(-202,-230),(-200,-190),(-145,-150),(-175,-204),(-193,-222),(-138,-164),(-126,-204),(-176,-246)],
    "ru-36225": [(-315,1158),(192,1206),(-116,1130),(-469,864),(-225,1064),(-454,834),(-483,840),(-335,1010)],
    "ru-83471": [(54,94),(74,108),(56,82),(77,142),(44,96),(56,96),(-25,-10),(24,50)],
    "ru-149670": [(166,228),(171,232),(116,176),(130,180),(158,190),(130,168),(134,188),(154,234)],
    "ru-1016844": [(78,68),(43,42),(54,44),(55,38),(86,76),(63,58),(73,72),(69,78)],
}


def cli(source, *args):
    return [sys.executable, "-m", "tools.m1_weekday_sensitivity", str(source), *args]


def twice(value):
    return 2 * Fraction(value)


def sign(value):
    return (value > 0) - (value < 0)


def verify_json(report):
    assert report["source_html_sha256"] == PIN
    assert report["source"] == ROUTE
    assert report["version"] == "matched-weekday-omission-v1"
    assert (report["observation_start"], report["observation_end"]) == ("2026-10-25", "2026-11-28")
    rows = report["rows"]
    assert len(rows) == 10
    assert {row["id"] for row in rows} == {
        "detail-" + key.replace("-", "-wikipedia-") for key in ORACLE
    }
    for row in rows:
        key = row["id"].removeprefix("detail-").replace("-wikipedia-", "-")
        expected = ORACLE[key]
        assert [x["weekday"] for x in row["omissions"]] == list(WEEKDAYS)
        assert [(twice(x["median"]), twice(x["adjacent"])) for x in row["omissions"]] == expected[1:], key
        for i, metric in enumerate(("median", "adjacent")):
            original = expected[0][i]
            values = [pair[i] for pair in expected[1:]]
            field = row[metric]
            assert (twice(field["original"]), twice(field["min"]), twice(field["max"])) == (
                original, min(values), max(values)), (key, metric)
            assert field["direction_sensitive"] is any(sign(x) != sign(original) for x in values)
    assert sum(row["median"]["direction_sensitive"] for row in rows) == 3
    assert sum(row["adjacent"]["direction_sensitive"] for row in rows) == 2
    return sorted(rows, key=lambda row: not (row["median"]["direction_sensitive"] or row["adjacent"]["direction_sensitive"]))


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    source = Path(sys.argv[1]).resolve()
    assert sha256(source.read_bytes()).hexdigest() == PIN
    OUT.mkdir(parents=True, exist_ok=True)
    outputs = {}
    for filename, args in (("weekday.json", ()), ("weekday.html", ("--html",))):
        command = cli(source, *args)
        payload = subprocess.check_output(command, cwd=ROOT, timeout=20)
        assert payload == subprocess.check_output(command, cwd=ROOT, timeout=20)
        (OUT / filename).write_bytes(payload)
        outputs[filename] = sha256(payload).hexdigest()
    rows = verify_json(json.loads((OUT / "weekday.json").read_bytes()))
    with TemporaryDirectory() as scratch:
        changed = Path(scratch) / "tampered.html"
        changed.write_bytes(source.read_bytes() + b"\n")
        rejection = subprocess.run(cli(changed), cwd=ROOT, capture_output=True, timeout=20)
        assert rejection.returncode == 2 and not rejection.stdout
        assert b"SHA-256 mismatch" in rejection.stderr
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(OUT)))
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
                response = page.goto(origin + "/weekday.html", wait_until="load")
                assert response.status == 200 and sha256(response.body()).hexdigest() == outputs["weekday.html"]
                assert page.locator("h1").count() == 1
                assert page.locator("html").get_attribute("lang") == "en"
                assert "dated historical diagnostic" in page.locator("main > p").first.inner_text()
                assert "3/10 median directions; 2/10 adjacent-week directions change." in page.locator("main").inner_text()
                cards = page.locator("main > section")
                assert cards.count() == 10
                for i, row in enumerate(rows):
                    card = cards.nth(i)
                    heading = card.locator("h2")
                    edition = row["id"].split("-")[1]
                    assert heading.inner_text() == row["title"] + " · " + edition.upper()
                    assert heading.get_attribute("lang") is None
                    assert heading.locator("span").count() == 1
                    title = heading.locator("span")
                    assert title.get_attribute("lang") == edition
                    assert title.inner_text() == row["title"]
                    assert card.locator("a").get_attribute("href") == ROUTE + "#" + row["id"]
                    assert card.locator("caption").count() == 1
                    assert card.locator("tbody tr").count() == 7
                    for j, entry in enumerate(row["omissions"]):
                        tr = card.locator("tbody tr").nth(j)
                        assert tr.locator("th").inner_text() == WEEKDAYS[j]
                        assert [Fraction(v) for v in tr.locator("td").all_inner_texts()] == [
                            Fraction(entry["median"]), Fraction(entry["adjacent"])]
                assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth
                    && [...document.querySelectorAll('section, table, code')].every(e =>
                        e.getBoundingClientRect().left >= 0 &&
                        e.getBoundingClientRect().right <= innerWidth + 1)""")
                def shot(label):
                    path = OUT / f"{width}-{label}.png"
                    page.screenshot(path=str(path))
                    screenshots[path.name] = sha256(path.read_bytes()).hexdigest()
                shot("overview")
                for i, row in enumerate(rows):
                    page.keyboard.press("Tab")
                    focus = page.locator(":focus")
                    assert focus.get_attribute("href") == ROUTE + "#" + row["id"]
                    assert focus.evaluate("""e => {
                        const s = getComputedStyle(e);
                        return s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2;
                    }""")
                    if i == 0:
                        shot("first-focus")
                page.keyboard.press("Tab")
                assert page.locator(":focus").get_attribute("href") == "https://github.com/drevendev/Dayflare"
                shot("feedback-focus")
                assert not foreign, foreign
                context.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    receipt = {"scope": "immutable Git input, local HTTP Chromium, no deployment",
               "source_sha256": PIN, "outputs": outputs, "screenshots": screenshots,
               "histories": 10, "observations": 350, "omission_pairs": 70,
               "original_pairs": 10, "median_sensitive": 3, "adjacent_sensitive": 2}
    (OUT / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print("PASS real pinned CLI JSON/HTML twice, 160 exact doubled deltas, 40 range bounds, tamper rejection, 320/390/1280 no-JS keyboard and tables")


if __name__ == "__main__":
    main()
