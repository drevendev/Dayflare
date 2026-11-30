"""Native HTTP acceptance for the pinned baseline reader; no public deployment."""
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
sys.path.insert(0, str(ROOT))
from tools.m1_baseline_reader import PAGES, ROUTES, number
from tools.m1_baseline_sensitivity import report
from playwright.sync_api import sync_playwright

OUT = ROOT / "artifacts/m1-baseline-reader-browser"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    receipt = {"scope": "local HTTP, no JavaScript, not deployed", "panels": {}}
    with TemporaryDirectory(prefix="dayflare-baseline-reader-") as scratch:
        parent = Path(scratch)
        folder = parent / "Dayflare"
        folder.mkdir()
        for panel in ("10", "19"):
            command = [sys.executable, "-m", "tools.m1_baseline_reader", panel]
            first = subprocess.check_output(command, cwd=ROOT, timeout=20)
            assert first == subprocess.check_output(command, cwd=ROOT, timeout=20)
            (folder / f"{panel}.html").write_bytes(first)
            (OUT / f"sensitivity-{panel}.html").write_bytes(first)
            data = report(panel)
            receipt["panels"][panel] = {
                "html_sha256": sha256(first).hexdigest(),
                "source_csv_sha256": data["source_csv_sha256"],
                "coverage": data["coverage"],
                "sensitive": data["direction_sensitive_count"],
                "screenshots": {},
            }
        server = ThreadingHTTPServer(
            ("127.0.0.1", 0), partial(QuietHandler, directory=str(parent)))
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        origin = f"http://127.0.0.1:{server.server_port}"
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                for panel, sensitive in (("10", 0), ("19", 4)):
                    data = report(panel)
                    rows = sorted(data["rows"], key=lambda row: not row["direction_sensitive"])
                    expected = [PAGES + ROUTES[panel] + "#detail-" +
                                row["project_page_id"].replace(".", "-").replace(":", "-")
                                for row in rows]
                    for width in (320, 390, 1280):
                        context = browser.new_context(
                            viewport={"width": width, "height": 844},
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
                        response = page.goto(f"{origin}/Dayflare/{panel}.html",
                                             wait_until="load", timeout=20000)
                        assert response.status == 200
                        assert response.body() == (folder / f"{panel}.html").read_bytes()
                        assert page.locator("h1").count() == 1
                        assert page.locator(".summary").inner_text().find(
                            f"{sensitive} / {panel} direction-sensitive") >= 0
                        assert data["observation_start"] in page.locator(".summary").inner_text()
                        assert data["observation_end"] in page.locator(".summary").inner_text()
                        cards = page.locator(".card")
                        assert cards.count() == int(panel)
                        assert page.locator(".card.sensitive").count() == sensitive
                        assert page.locator(".card a").evaluate_all(
                            "(links) => links.map(link => link.href)") == expected
                        for i, row in enumerate(rows):
                            card = cards.nth(i)
                            assert card.locator("h3").inner_text() == row["title"]
                            assert card.locator("dd").all_inner_texts() == [
                                number(row["leave_one_out_min_delta"]) + " to " +
                                number(row["leave_one_out_max_delta"]),
                                number(row["mean_delta_exact"]),
                                "Different" if row["mean_direction_differs"] else "Same",
                            ]
                            assert ("sensitive" in card.get_attribute("class").split()) == row["direction_sensitive"]
                        assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth
                            && [...document.querySelectorAll('.card, code')].every(e =>
                                e.getBoundingClientRect().left >= 0 &&
                                e.getBoundingClientRect().right <= innerWidth + 1)""")
                        shots = receipt["panels"][panel]["screenshots"]
                        overview = OUT / f"{panel}-{width}-overview.png"
                        page.screenshot(path=str(overview))
                        shots[overview.name] = sha256(overview.read_bytes()).hexdigest()
                        for i, href in enumerate(expected):
                            page.keyboard.press("Tab")
                            focus = page.locator(":focus")
                            assert focus.get_attribute("href") == href
                            assert focus.evaluate("""e => {
                                const s = getComputedStyle(e);
                                return s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2;
                            }""")
                            if i == 0:
                                focused = OUT / f"{panel}-{width}-first-focus.png"
                                page.screenshot(path=str(focused))
                                shots[focused.name] = sha256(focused.read_bytes()).hexdigest()
                        assert not foreign, foreign
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                        context.close()
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=5)
    (OUT / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print("PASS pinned 10/19 baseline readers: 320/390/1280, no-JS, all 29 keyboard links per width, exact values, no overflow")
    print("NOT VERIFIED: public Pages, external link navigation or upstream authentication")


if __name__ == "__main__":
    main()
