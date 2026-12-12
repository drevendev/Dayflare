"""Check actual 30-title source-derived HTML in Chromium before retaining it.

This is bounded local-HTTP visitor acceptance, NOT independent Wikimedia origin
verification, public deployment, a release approval, or a universal pageview ranking.
"""
from __future__ import annotations

import argparse
from io import BytesIO
from statistics import median
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit
from zipfile import ZipFile
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading

from playwright.sync_api import expect, sync_playwright
from browser_source_release import assert_pair_charts, key, rows


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def source_candidate(source_zip: Path, expected_sha: str, manifest: dict) -> dict:
    """Bind interaction expectations to the same pinned, already replayed archive."""
    with source_zip.open("rb") as stream:
        raw = stream.read(4 * 1024 * 1024 + 1)
    assert len(raw) <= 4 * 1024 * 1024 and sha256(raw).hexdigest() == expected_sha
    with ZipFile(BytesIO(raw)) as archive:
        members = [info for info in archive.infolist()
                   if info.filename == "m1-30-source/candidate.json"]
        assert len(members) == 1 and members[0].file_size <= 1024 * 1024
        candidate_raw = archive.read(members[0])
    assert sha256(candidate_raw).hexdigest() == manifest["candidate_sha256"]
    candidate = json.loads(candidate_raw)
    for field in ("dataset_id", "observation_end", "retrieved_at"):
        assert candidate[field] == manifest[field], field
    histories = candidate["series"]
    assert len(histories) == len({key(row) for row in histories}) == 30
    assert all(len(row["daily"]) == 35 for row in histories)
    return candidate


def check_interactions(browser, url, candidate, manifest, screenshots):
    """Use actual retained source counts, not values extracted from rendered charts."""
    histories = candidate["series"]
    expected = {}
    for row in histories:
        weeks = [sum(day["views"] for day in row["daily"][i:i + 7])
                 for i in range(0, 35, 7)]
        if (weeks[-1] - median(weeks[:4])) * (weeks[-1] - weeks[-2]) < 0:
            expected[key(row)] = row
    en = next(row for row in histories if row["project"] == "en.wikipedia")
    ru = next(row for row in histories if row["project"] == "ru.wikipedia")
    receipt = []
    for width in (320, 390, 1280):
        page = browser.new_page(viewport={"width": width, "height": 850},
                                accept_downloads=True, reduced_motion="reduce")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            response = page.goto(url, wait_until="domcontentloaded")
            assert response is not None and response.ok
            assert sha256(response.body()).hexdigest() == manifest["html_sha256"]
            expect(page.locator(".cards > .card:visible")).to_have_count(30)
            expect(page.locator("#compare-table tbody tr:visible")).to_have_count(30)
            page.locator("#atlas-step-direction").select_option("opposite")
            cards = page.locator(".cards > .card:visible")
            compare = page.locator("#compare-table tbody tr:visible")
            expect(cards).to_have_count(len(expected))
            expect(compare).to_have_count(len(expected))
            for locator in (cards, compare):
                assert set(locator.evaluate_all("els => els.map(el => el.dataset.series)")) == set(expected)
            if expected:
                with page.expect_download() as event:
                    page.locator("#compare-daily-csv").click()
                exported = rows(event.value)
                assert len(exported) == 1 + 35 * len(expected)
                assert exported[0][-2:] == ["utc_date", "daily_requests"]
                assert all(line[:3] == [manifest["candidate_sha256"],
                    candidate["method_version"], manifest["observation_end"]] for line in exported[1:])
                assert {(line[3], line[4], line[-2], line[-1]) for line in exported[1:]} == {
                    (ident, row["project"], day["date"], str(day["views"]))
                    for ident, row in expected.items() for day in row["daily"]}
            page.locator("#atlas-results").scroll_into_view_if_needed()
            shots = []
            def capture(name, locator=None):
                path = screenshots / f"30-interaction-{width}-{name}.png"
                if locator is None:
                    page.screenshot(path=str(path), animations="disabled")
                else:
                    locator.screenshot(path=str(path), animations="disabled")
                shots.append({"screenshot": path.name, "sha256": sha256(path.read_bytes()).hexdigest()})
            capture("opposite")
            page.locator("#pair-left").select_option(key(en))
            page.locator("#pair-right").select_option(key(ru))
            charts = assert_pair_charts(page, (en, ru))
            capture("pair", charts)
            share = page.locator("#pair-share").get_attribute("href")
            assert share
            params = parse_qs(urlsplit(share).query, keep_blank_values=True)
            assert params["af_dataset"] == [manifest["candidate_sha256"]]
            assert params["af_step"] == ["opposite"]
            page.goto(share, wait_until="domcontentloaded")
            expect(page.locator("#pair-left")).to_have_value(key(en))
            expect(page.locator("#pair-right")).to_have_value(key(ru))
            expect(page.locator("#atlas-step-direction")).to_have_value("opposite")
            expect(page.locator(".cards > .card:visible")).to_have_count(len(expected))
            charts = assert_pair_charts(page, (en, ru))
            capture("restored-pair", charts)
            with page.expect_download() as event:
                page.locator("#pair-daily-csv").click()
            exported = rows(event.value)
            assert len(exported) == 71
            assert all(line[:3] == [manifest["candidate_sha256"],
                candidate["method_version"], manifest["observation_end"]] for line in exported[1:])
            assert [(line[3], line[4], line[-2], line[-1]) for line in exported[1:]] == [
                (key(row), row["project"], day["date"], str(day["views"]))
                for row in (en, ru) for day in row["daily"]]
            page.locator("#atlas-query").fill("no title matches this 30-title archive")
            expect(page.locator(".cards > .card:visible")).to_have_count(0)
            expect(page.locator("#compare-table tbody tr:visible")).to_have_count(0)
            empty = page.locator("#atlas-empty")
            expect(empty).to_be_visible()
            expect(empty).to_contain_text("No matching titles")
            expect(empty).to_contain_text("Show all")
            assert_pair_charts(page, (en, ru))
            empty.scroll_into_view_if_needed()
            expect(empty).to_be_in_viewport(ratio=1)
            capture("empty")
            parts = urlsplit(share)
            params["af_dataset"] = ["0" * 64 if manifest["candidate_sha256"] != "0" * 64 else "1" * 64]
            page.goto(urlunsplit(parts._replace(query=urlencode(params, doseq=True))),
                      wait_until="domcontentloaded")
            expect(page.locator("#atlas-filter-warning")).to_be_visible()
            expect(page.locator("#pair-daily-charts")).to_be_hidden()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
            receipt.append({"width": width, "opposite_ids": sorted(expected),
                            "pair_ids": [key(en), key(ru)], "pair_coordinates": 70,
                            "pair_csv_rows": 70, "screenshots": shots})
            print(f"PASS {width}px: exact source filters, pair geometry, CSV and share")
        finally:
            page.close()
    return receipt


def check_feedback(browser, url, manifest, screenshots):
    """Check the real opt-in reader's native footer and retain focused screenshots."""
    receipts = []
    for width in (320, 390, 1280):
        for enabled in (False, True):
            page = browser.new_page(viewport={"width": width, "height": 844},
                                    java_script_enabled=enabled, reduced_motion="reduce")
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            try:
                response = page.goto(url, wait_until="domcontentloaded")
                assert response is not None and response.ok
                assert sha256(response.body()).hexdigest() == manifest["html_sha256"]
                link = page.locator("footer #source-feedback")
                expect(link).to_have_count(1)
                expect(link).to_have_attribute("href", "https://github.com/drevendev/Dayflare")
                expect(link).to_have_text("Source and feedback on GitHub")
                link.focus()
                page.keyboard.press("Shift+Tab")
                page.keyboard.press("Tab")
                expect(link).to_be_focused()
                geometry = link.evaluate("""el => {
                    const r = el.getBoundingClientRect();
                    const s = getComputedStyle(el);
                    return {left:r.left, right:r.right, top:r.top, bottom:r.bottom,
                            focus:el.matches(':focus-visible'), outline:s.outlineStyle,
                            outlineWidth:parseFloat(s.outlineWidth),
                            noOverflow:document.documentElement.scrollWidth <= innerWidth};
                }""")
                assert geometry["focus"] and geometry["outline"] != "none" and geometry["outlineWidth"] > 0, geometry
                assert 0 <= geometry["left"] < geometry["right"] <= width and geometry["noOverflow"], geometry
                assert 0 <= geometry["top"] < geometry["bottom"] <= 844, geometry
                assert not errors, errors
                path = screenshots / f"30-feedback-{width}-{'js' if enabled else 'nojs'}.png"
                page.screenshot(path=str(path), animations="disabled")
                receipts.append({"width": width, "javascript": enabled,
                                 "geometry": geometry, "screenshot": path.name,
                                 "sha256": sha256(path.read_bytes()).hexdigest()})
                print(f"PASS {width}px JS={enabled}: native feedback link and keyboard focus")
            finally:
                page.close()
    return receipts


def check(preview: Path, screenshots: Path, *, render_only: bool = False,
          source_zip: Path | None = None, expected_sha: str | None = None,
          require_source_feedback: bool = False, historical_edition: bool = False) -> None:
    html = (preview / "index.html").read_bytes()
    manifest = json.loads((preview / "preview-manifest.json").read_bytes())
    expected_status = ("HOSTED_EDITION_CANDIDATE_NOT_PUBLISHED" if historical_edition
                       else "LOCAL_PREVIEW_NOT_PUBLISHED")
    if (manifest.get("html_sha256") != sha256(html).hexdigest()
            or manifest.get("series") != 30
            or manifest.get("publication_status") != expected_status
            or len(html) > 2_000_000):
        raise AssertionError("30-title preview manifest or HTML integrity mismatch")
    assert (source_zip is None) == (expected_sha is None)
    assert not (source_zip is not None and render_only), "interaction replay requires local HTTP"
    candidate = source_candidate(source_zip, expected_sha, manifest) if source_zip is not None else None
    assert not require_source_feedback or candidate is not None, "feedback acceptance requires exact source and HTTP"
    if historical_edition:
        assert candidate is not None, "historical edition requires exact source and HTTP"
        assert manifest.get("provenance_status") == "runtime_reported_transport_not_independently_authenticated"
    interactions = []
    feedback = []
    screenshots.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0),
        partial(QuietHandler, directory=str(preview.parent)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    receipts = []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True,
                executable_path=os.environ.get("CHROMIUM_EXECUTABLE") or None,
                args=["--no-sandbox"] if os.environ.get("CHROMIUM_EXECUTABLE") else [])
            try:
                for width, javascript in ((320, False), (390, True), (1280, False)):
                    page = browser.new_page(viewport={"width": width, "height": 820},
                        java_script_enabled=javascript, reduced_motion="reduce")
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    try:
                        if render_only:
                            page.set_content(html.decode("utf-8"), wait_until="domcontentloaded")
                        else:
                            page.goto(f"http://127.0.0.1:{server.server_port}/{preview.name}/",
                                wait_until="domcontentloaded", timeout=30000)
                        page.locator("article .scroll tbody tr").first.wait_for()
                        assert page.locator(".card").count() == 30
                        assert page.locator("article").count() == 30
                        assert page.locator("article .scroll tbody tr").count() == 1050
                        warning = page.locator(".warning").inner_text()
                        if historical_edition:
                            assert page.title() == "Dayflare · dated attention atlas (historical snapshot)"
                            assert warning.startswith("HISTORICAL SNAPSHOT — UPSTREAM ORIGIN NOT INDEPENDENTLY VERIFIED")
                            assert "This dated snapshot is not a live feed" in warning
                            assert "offline preview" not in warning
                            assert "A dated snapshot is not a live feed." in page.locator("footer").inner_text()
                        else:
                            assert warning.startswith("LOCAL EVIDENCE")
                        assert page.locator(".save-snapshot").get_attribute("href") == ""
                        assert page.locator('a[href="#overview"]').count() >= 1
                        geometry = page.evaluate("""() => ({
                            viewport: innerWidth,
                            document: document.documentElement.scrollWidth,
                            overflowingTitles: [...document.querySelectorAll('article h3')]
                                .filter(el => el.scrollWidth > el.clientWidth)
                                .map(el => ({title: el.textContent,
                                             actual: el.scrollWidth, available: el.clientWidth})),
                            overflowingCardTitles: [...document.querySelectorAll('.card h3')]
                                .filter(el => el.scrollWidth > el.clientWidth)
                                .map(el => ({title: el.textContent,
                                             actual: el.scrollWidth, available: el.clientWidth}))
                        })""")
                        assert geometry["document"] <= geometry["viewport"], geometry
                        assert not geometry["overflowingTitles"], geometry
                        assert not geometry["overflowingCardTitles"], geometry
                        assert not errors, errors
                        filename = f"30-title-{width}-{'js' if javascript else 'nojs'}.png"
                        image = screenshots / filename
                        page.screenshot(path=str(image), full_page=False)
                        receipts.append({"width": width, "javascript": javascript,
                            "screenshot": filename, "sha256": sha256(image.read_bytes()).hexdigest(),
                            "document_width": geometry["document"]})
                        if not render_only:
                            # The static link must actually download the original document,
                            # not a DOM serialization, error response or a different snapshot.
                            link = page.locator(".save-snapshot")
                            expected_name = ("dayflare-m1-" + manifest["observation_end"]
                                             + "-" + manifest["candidate_sha256"][:12] + ".html")
                            assert link.get_attribute("download") == expected_name
                            with page.expect_download(timeout=10000) as pending:
                                link.click()
                            downloaded = pending.value
                            assert downloaded.suggested_filename == expected_name
                            assert downloaded.failure() is None
                            assert sha256(downloaded.path().read_bytes()).hexdigest() == manifest["html_sha256"]
                            downloaded.delete()
                            print(f"PASS {width}px: exact dated HTML download")
                        assert not errors, errors
                        print(f"PASS {width}px {'JS' if javascript else 'NO-JS'}: "
                              "30 cards, 1050 daily rows, evidence, no overflow")
                    finally:
                        page.close()
                if candidate is not None:
                    interactions = check_interactions(browser,
                        f"http://127.0.0.1:{server.server_port}/{preview.name}/",
                        candidate, manifest, screenshots)
                if require_source_feedback:
                    feedback = check_feedback(browser,
                        f"http://127.0.0.1:{server.server_port}/{preview.name}/",
                        manifest, screenshots)
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    (screenshots / "receipt.json").write_text(json.dumps({
        "schema_version": "dayflare.m1-30-real-output-browser.v1",
        "html_sha256": sha256(html).hexdigest(),
        "mode": "RENDER_ONLY_NOT_HTTP" if render_only else "LOCAL_HTTP_NOT_PUBLIC",
        "screenshots": receipts,
        "source_interactions": interactions,
        **({"source_feedback": feedback} if require_source_feedback else {}),
        **({"historical_edition": True} if historical_edition else {}),
        "source_zip_sha256": expected_sha,
        "status": "NOT_PUBLISHED_NOT_LIVE_VERIFIED",
    }, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("preview", type=Path)
    parser.add_argument("screenshots", type=Path)
    parser.add_argument("--render-only", action="store_true", help="CSS/DOM only; NOT HTTP acceptance")
    parser.add_argument("--source-zip", type=Path, help="already replayed original Actions ZIP")
    parser.add_argument("--expected-sha256", help="independent original ZIP pin")
    parser.add_argument("--require-source-feedback", action="store_true",
                        help="also verify native footer against exact source-bound reader")
    parser.add_argument("--historical-edition", action="store_true",
                        help="require real source and historical-hosted candidate copy")
    args = parser.parse_args()
    check(args.preview, args.screenshots, render_only=args.render_only,
          source_zip=args.source_zip, expected_sha=args.expected_sha256,
          require_source_feedback=args.require_source_feedback,
          historical_edition=args.historical_edition)
