"""Native Chromium HTTP acceptance of the bounded, retained M0 visitor atlas.

This checks the real release bytes under /Dayflare/ without browser API shims.
It is NOT a GitHub Pages deployment or public-site verification.
"""
from __future__ import annotations

from contextlib import contextmanager
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
from threading import Thread
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import urlopen
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
ARCHIVE = "evidence/d02-20261018/source.zip"
WIDTHS = (320, 390, 1280)
IMAGES = {f"{w}-{s}.png" for w in WIDTHS for s in
          ("overview", "detail", "comparison", "recovery")}
IMAGES |= {"390-nojs.png", "390-missing-data.png", "390-identity.png", "1280-identity.png"}
IMAGES |= {"390-identity-filtered.png", "1280-identity-filtered.png",
           "390-identity-empty.png", "1280-identity-empty.png"}
IMAGES |= {"390-cross-subject.png", "1280-cross-subject.png"}
# Visual acceptance must retain the *expanded* subject disclosure, not only
# the default collapsed homepage at each of the three actual viewports.
IMAGES |= {f"{w}-subjects-open.png" for w in WIDTHS}
IMAGES |= {f"{w}-hero-compare.png" for w in WIDTHS}
IMAGES |= {"390-curated.png", "1280-curated.png", "390-curated-detail.png", "1280-curated-detail.png",
           "390-curated-filtered.png", "1280-curated-filtered.png",
           "390-curated-compare.png", "1280-curated-compare.png"}

IMAGES |= {f"{w}-one-request-synthetic.png" for w in WIDTHS}
IMAGES |= {f"{w}-one-request-{state}.png" for w in WIDTHS
           for state in ("source", "table")}
IMAGES |= {f"{w}-one-request-dec25-{state}.png" for w in WIDTHS
           for state in ("source", "en", "ru")}


def stage(members, root):
    root.mkdir(parents=True, exist_ok=True)
    for name, payload in sorted(members.items()):
        p = PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or not p.parts:
            raise ValueError("Unsafe release path")
        target = root.joinpath(*p.parts)
        if not target.resolve().is_relative_to(root.resolve()):
            raise ValueError("Escaping release root")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as out:
            out.write(payload)


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


@contextmanager
def server(root):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(root)))
    thread = Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}/Dayflare/"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def changed_query(url, key, value):
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k != key]
    query.append((key, value))
    return urlunsplit(parts._replace(query=urlencode(query)))


def cards(page):
    page.locator("#cards .card").first.wait_for(timeout=18000)
    assert page.locator("#cards .card").count() == 6


def no_overflow(page):
    assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")


# Synthetic renderer regression only; not a measured dataset or Pages release.
def one_request_fixture():
    from tools.m1_one_request_sensitivity import measure, scenarios
    from tools.m1_one_request_view import render_html

    return render_html({
        "source": "SYNTHETIC TEST FIXTURE — not Wikimedia observations",
        "source_html_sha256": "0" * 64,
        "observation_start": "2026-11-21",
        "observation_end": "2026-12-25",
        "rows": [
            {"id": "detail-en-wikipedia-1", "title": "Synthetic stable & long title " * 4,
             "weeks": [10, 12, 14, 16, 30]},
            {"id": "detail-ru-wikipedia-2", "title": "Синтетический пример — равные недели",
             "weeks": [10] * 5},
            {"id": "detail-ru-wikipedia-3", "title": "Синтетический нулевой пример",
             "weeks": [0] * 5},
        ],
    }, measure, scenarios).encode("utf-8")


def one_request_view(browser, address, width, pictures):
    context = browser.new_context(viewport={"width": width, "height": 820},
                                  java_script_enabled=False, reduced_motion="reduce")
    try:
        page = context.new_page()
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        response = page.goto(address + "synthetic-one-request.html", wait_until="load", timeout=16000)
        assert response and response.status == 200
        assert page.locator("main h1").inner_text() == "Would one request change the direction?"
        assert "SYNTHETIC TEST FIXTURE" in page.locator("main").inner_text()
        intro = page.locator("main > p").first.inner_text()
        assert "25 hypothetical variants" in intro
        assert "Median direction changes: 2/3" in intro
        assert "Prior-week direction changes: 2/3" in intro
        disclosure = page.locator("main > .source-summary")
        assert disclosure.inner_text() == "Local diagnostic — not a public release. Source reader: SYNTHETIC TEST FIXTURE — not Wikimedia observations."
        assert disclosure.evaluate("el => el.previousElementSibling === el.parentElement.querySelector('p') && el.nextElementSibling.tagName === 'P'")
        bounds = disclosure.bounding_box()
        assert bounds and bounds["y"] >= 0 and bounds["y"] + bounds["height"] <= 820
        assert bounds["x"] >= 0 and bounds["x"] + bounds["width"] <= width
        page.screenshot(path=str(pictures / f"{width}-one-request-source.png"))
        cards = page.locator("main > details")
        assert cards.count() == 3
        no_overflow(page)
        for i, count in enumerate((11, 11, 6)):
            card = cards.nth(i)
            summary = card.locator("summary")
            title = summary.locator(":scope > span[lang]")
            assert title.count() == 1
            assert title.get_attribute("lang") == ("en" if i == 0 else "ru")
            assert summary.locator(".metrics").evaluate("el => el.closest('[lang]').lang") == "en"
            assert summary.locator(".status").evaluate("el => el.closest('[lang]').lang") == "en"
            assert card.get_attribute("open") is None
            assert not card.locator("table").is_visible()
            page.keyboard.press("Tab")
            assert summary.evaluate("el => document.activeElement === el")
            assert summary.evaluate("el => getComputedStyle(el).outlineStyle !== 'none' && parseFloat(getComputedStyle(el).outlineWidth) >= 2")
            assert summary.bounding_box()["height"] >= 44
            page.keyboard.press("Enter")
            assert card.get_attribute("open") is not None
            assert card.locator("table").is_visible()
            assert card.locator("tbody tr").count() == count
            no_overflow(page)
            if i == 0:
                assert card.locator("tbody tr").first.locator("td").all_text_contents() == ["+17", "+14"]
                page.screenshot(path=str(pictures / f"{width}-one-request-synthetic.png"))
                table = card.locator("table")
                caption = table.locator("caption")
                caption.evaluate("el => window.scrollBy(0, Math.floor(el.getBoundingClientRect().top) - 16)")
                for name, target in (("caption", caption), ("header", table.locator("thead")),
                                     ("observed row", table.locator("tbody tr").first)):
                    bounds = target.bounding_box()
                    assert bounds and bounds["y"] >= 0 and bounds["y"] + bounds["height"] <= 820, (width, name, bounds)
                    assert bounds["x"] >= 0 and bounds["x"] + bounds["width"] <= width, (width, name, bounds)
                assert summary.evaluate("el => document.activeElement === el")
                no_overflow(page)
                page.screenshot(path=str(pictures / f"{width}-one-request-table.png"))
            elif i == 1:
                assert card.locator(".status").inner_text() == "Median direction changes; prior-week direction changes"
            else:
                assert all(": -1" not in s for s in card.locator("tbody th").all_text_contents())
            page.keyboard.press("Space")
            assert card.get_attribute("open") is None
            assert not card.locator("table").is_visible()
            no_overflow(page)
        assert requests and all(urlsplit(url).hostname == "127.0.0.1" for url in requests)
    finally:
        context.close()


# Frozen consumer-output regression from independently replayed Dec25 daily
# source (PR #574 comment 8200229356). These 100 weekly sums are not a second
# source of truth; the exact previously checked rendered bytes are the gate.
def one_request_dec25_fixture():
    from tools.m1_one_request_sensitivity import measure, scenarios
    from tools.m1_one_request_view import render_html
    from tools.m1_weekday_sensitivity import DEC25_PIN, DEC25_SOURCE, DEC25_IDS

    weekly = (
        ("en", 155311, "War and Peace", [12389,12675,14269,13767,14347]),
        ("en", 18839, "Music", [12989,16342,16971,25372,14018]),
        ("en", 23713433, "Novel", [6223,5001,5336,4638,4083]),
        ("en", 23976719, "Football", [7188,7132,7000,7004,7017]),
        ("en", 25202, "Quantum mechanics", [12556,13746,13588,11474,9544]),
        ("en", 3921, "Basketball", [13718,15598,14323,14872,12506]),
        ("en", 4650, "Black hole", [28440,30237,31087,24743,25250]),
        ("en", 5134, "Chess", [21510,29103,41155,55823,37592]),
        ("en", 5363, "Video game", [14138,16384,16368,15932,11075]),
        ("en", 5973, "Cinema", [698,633,481,515,572]),
        ("ru", 10646, "Шахматы", [4067,4771,5710,5346,4283]),
        ("ru", 1200, "Кинематограф", [956,987,1058,976,873]),
        ("ru", 30265, "Баскетбол", [3825,4184,3938,3918,3011]),
        ("ru", 463, "Музыка", [1291,1583,1456,1321,1053]),
        ("ru", 4665, "Квантовая механика", [1530,1407,1716,2199,1274]),
        ("ru", 50260, "Роман", [990,986,937,921,779]),
        ("ru", 6269, "Война и мир", [3269,3777,3708,3281,3008]),
        ("ru", 7638, "Компьютерная игра", [1812,1546,1496,1428,1238]),
        ("ru", 7963, "Футбол", [3552,3545,3751,3369,2289]),
        ("ru", 8474, "Чёрная дыра", [5841,6987,6799,6013,4649]),
    )
    rows = [{"id": f"detail-{edition}-wikipedia-{number}", "title": title,
             "weeks": counts} for edition, number, title, counts in weekly]
    assert len(rows) == 20 and {row["id"] for row in rows} == DEC25_IDS
    payload = render_html({
        "source": DEC25_SOURCE, "source_html_sha256": DEC25_PIN,
        "observation_start": "2026-11-21", "observation_end": "2026-12-25",
        "rows": rows,
    }, measure, scenarios).encode("utf-8")
    assert hashlib.sha256(payload).hexdigest() == "dedbab3b74e47136d1c84c607dfee0bf9b3672395bb8becb1bab25c5678e3340"
    return payload


def one_request_dec25_view(browser, address, width, pictures, payload):
    context = browser.new_context(viewport={"width": width, "height": 820},
                                  java_script_enabled=False, reduced_motion="reduce")
    try:
        page = context.new_page()
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        response = page.goto(address + "dec25-one-request.html", wait_until="load", timeout=16000)
        assert response and response.status == 200 and response.body() == payload
        intro = page.locator("main > p").first.inner_text()
        assert "2026-11-21–2026-12-25 UTC" in intro
        assert "20 selected title histories; 200 hypothetical variants" in intro
        assert "Median direction changes: 0/20" in intro
        assert "Prior-week direction changes: 0/20" in intro
        disclosure = page.locator("main > .source-summary")
        assert "Local diagnostic — not a public release" in disclosure.inner_text()
        assert "18074669196" in disclosure.inner_text()
        bounds = disclosure.bounding_box()
        assert bounds and bounds["y"] >= 0 and bounds["y"] + bounds["height"] <= 820
        no_overflow(page)
        page.screenshot(path=str(pictures / f"{width}-one-request-dec25-source.png"))
        cards = page.locator("main > details")
        assert cards.count() == 20
        assert len(set(cards.evaluate_all("els => els.map(el => el.id)"))) == 20
        expected = {"detail-en-wikipedia-155311": ["+1126", "+580"],
                    "detail-ru-wikipedia-10646": ["-1551/2", "-1063"]}
        for i in range(20):
            card = cards.nth(i)
            summary = card.locator("summary")
            title = summary.locator(":scope > span[lang]")
            assert title.count() == 1
            assert title.get_attribute("lang") == card.get_attribute("id").split("-")[1]
            assert summary.locator(".metrics").evaluate("el => el.closest('[lang]').lang") == "en"
            assert summary.locator(".status").evaluate("el => el.closest('[lang]').lang") == "en"
            assert card.get_attribute("open") is None
            page.keyboard.press("Tab")
            assert summary.evaluate("el => document.activeElement === el")
            assert summary.evaluate("el => getComputedStyle(el).outlineStyle !== 'none' && parseFloat(getComputedStyle(el).outlineWidth) >= 2")
            assert summary.bounding_box()["height"] >= 44
            page.keyboard.press("Enter")
            assert card.get_attribute("open") is not None
            assert card.locator(".status").inner_text() == "Median direction unchanged; prior-week direction unchanged"
            table = card.locator("table")
            assert table.is_visible() and table.locator("tbody tr").count() == 11
            assert table.locator("tbody th").all_text_contents() == ["Observed"] + [
                f"Week {week}: {adjustment:+d}" for week in range(1, 6) for adjustment in (-1, 1)]
            no_overflow(page)
            key = card.get_attribute("id")
            if key in expected:
                assert table.locator("tbody tr").first.locator("td").all_text_contents() == expected[key]
                caption = table.locator("caption")
                caption.evaluate("el => window.scrollBy(0, Math.floor(el.getBoundingClientRect().top) - 16)")
                for name, target in (("caption", caption), ("header", table.locator("thead")),
                                     ("observed row", table.locator("tbody tr").first)):
                    bounds = target.bounding_box()
                    assert bounds and bounds["y"] >= 0 and bounds["y"] + bounds["height"] <= 820, (width, key, name, bounds)
                    assert bounds["x"] >= 0 and bounds["x"] + bounds["width"] <= width, (width, key, name, bounds)
                assert summary.evaluate("el => document.activeElement === el")
                page.screenshot(path=str(pictures / f"{width}-one-request-dec25-{key.split('-')[1]}.png"))
            page.keyboard.press("Space")
            assert card.get_attribute("open") is None and not table.is_visible()
            no_overflow(page)
        assert requests and all(urlsplit(url).hostname == "127.0.0.1" for url in requests)
    finally:
        context.close()


def visitor(browser, address, width, pictures):
    context = browser.new_context(viewport={"width": width, "height": 820},
                                  reduced_motion="reduce")
    try:
        page = context.new_page()
        errors, requests = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: requests.append(r.url))
        response = page.goto(address, wait_until="load", timeout=16000)
        assert response and response.status == 200
        assert urlsplit(page.url).path == "/Dayflare/"
        cards(page)
        # This HTTP fixture serves M0 only: never offer a broken local m1/.
        # The current release is an honest self-contained HTML download;
        # published Pages root upgrades the target separately.
        primary = page.locator("#latest-atlas")
        assert primary.get_attribute("href") == (
            "https://raw.githubusercontent.com/drevendev/Dayflare/4851d6a7e106f02261b6e7a58226295ac94a664d/m1/index.html")
        assert "Download latest M1 atlas HTML" in primary.inner_text()
        archive_footer = page.locator(".hero-foot")
        archive_copy = archive_footer.inner_text()
        assert "ACCEPTED DATED M1 ARCHIVE" in archive_copy
        assert "700 exact daily observations" in archive_copy
        assert "historical, not live" in archive_copy
        assert "not a verified hosted service" in archive_copy
        assert "22 Sep – 26 Oct 2026 UTC" not in archive_copy
        assert "retrieved 29 Oct 2026" not in archive_copy
        manifest_link = archive_footer.locator(
            'a[href="https://github.com/drevendev/Dayflare/blob/gh-pages/m1/release-manifest.json"]')
        assert manifest_link.count() == 1
        assert "versioned release manifest" in manifest_link.inner_text()
        previous_m1 = page.locator(".notice[aria-label='20 source-bound measured subject histories']")
        assert "700 exact daily" in previous_m1.inner_text()
        previous_archive = page.locator(".notice[aria-label='Earlier six-series sample freshness']")
        assert "EARLIER SIX-SERIES SAMPLE" in previous_archive.inner_text()
        assert "14 September 2026" in previous_archive.inner_text()
        # Independent source-observation route remains distinct from M0 pageviews.
        assert page.locator(".notice[aria-label='Additional observed identity evidence'] a").get_attribute("href") == "identities-m1-20261024.html"
        assert page.evaluate('typeof crypto.subtle === "object"')
        assert page.evaluate('typeof DecompressionStream === "function"')
        assert requests and all(urlsplit(u).hostname == "127.0.0.1" for u in requests)
        no_overflow(page)
        page.screenshot(path=str(pictures / f"{width}-overview.png"), full_page=True)
        # Direct dated subject shortcuts are accessible before opening details.
        shortcuts = page.locator('.m1-subject-shortcuts a')
        assert shortcuts.count() == 5
        assert not page.locator('#m1-subject-quicklinks').evaluate('(el) => el.open')
        for index, slug in enumerate(('books', 'culture', 'games', 'science', 'sport')):
            link = shortcuts.nth(index)
            assert link.get_attribute('href') == f'#m1-subject-{slug}'
            assert link.evaluate('(el) => el.getBoundingClientRect().height >= 44')
        shortcuts.nth(3).focus()
        page.keyboard.press('Enter')
        assert urlsplit(page.url).fragment == 'm1-subject-science'
        assert page.locator('#m1-subject-quicklinks').evaluate('(el) => el.open')
        page.wait_for_function("document.activeElement.id === 'm1-subject-science'")
        assert page.locator('#m1-subject-science').is_visible()
        no_overflow(page)
        page.locator('#m1-subject-quicklinks summary').click()  # Restore initial layout.
        assert not page.locator('#m1-subject-quicklinks').evaluate('(el) => el.open')

        # The accepted M1 download comes first in reading/tab order;
        # the older dated comparison remains a real navigable secondary route.
        assert page.locator(".hero-actions a").first.get_attribute("id") == "latest-atlas"
        direct = page.locator("a.hero-compare")
        assert direct.count() == 1
        bounds = direct.evaluate("""(el) => {
            const r = el.getBoundingClientRect();
            return {top:r.top, bottom:r.bottom, left:r.left, right:r.right,
                    height:r.height, viewportHeight:innerHeight, viewportWidth:innerWidth};
        }""")
        assert bounds["height"] >= 44, bounds
        assert (bounds["left"] >= 0 and bounds["right"] <= bounds["viewportWidth"]), bounds
        direct.scroll_into_view_if_needed()
        assert direct.is_visible()  # Older archive can be below the first viewport.
        assert "19 Sep–23 Oct 2026" in direct.inner_text()
        route = direct.get_attribute("href")
        assert route and route.endswith("#curated-compare")
        assert "m1-curated-20261023-d96477427ece" in route
        compare_tab = context.new_page()
        compare_tab.on("pageerror", lambda e: errors.append(str(e)))
        target = compare_tab.goto(address + route, wait_until="load", timeout=16000)
        assert target and target.status == 200
        compare_tab.locator("#curated-compare-results").wait_for(state="visible", timeout=18000)
        assert compare_tab.locator("#curated-compare-a").input_value() == "topic-en-3921"
        assert compare_tab.locator("#curated-compare-b").input_value() == "topic-en-5134"
        assert "Exact 35-day comparison" in compare_tab.locator("#curated-compare-status").inner_text()
        assert compare_tab.locator("#curated-compare-weeks tbody tr").count() == 5
        last_week = compare_tab.locator("#curated-compare-weeks tbody tr").last.inner_text()
        assert "37,759" in last_week and "25,917" in last_week, last_week
        no_overflow(compare_tab)
        compare_tab.screenshot(path=str(pictures / f"{width}-hero-compare.png"), full_page=True)
        compare_tab.reload(wait_until="load", timeout=16000)
        compare_tab.locator("#curated-compare-results").wait_for(state="visible", timeout=18000)
        assert compare_tab.locator("#curated-compare-a").input_value() == "topic-en-3921"
        assert compare_tab.locator("#curated-compare-b").input_value() == "topic-en-5134"
        compare_tab.close()

        # Five dated EN/RU title pairs, not verified shared entities or populations.
        subjects_tab = context.new_page()
        subjects_tab.on("pageerror", lambda e: errors.append(str(e)))
        subjects_tab.goto(address, wait_until="load", timeout=16000)
        subjects_tab.locator("#m1-subject-quicklinks summary").click()
        cross_links = subjects_tab.locator(".m1-pair-compare")
        subject_cases = (
            ("Books", "topic-en-155311", "topic-ru-6269", "14,110", "3,792"),
            ("Culture", "topic-en-18839", "topic-ru-463", "19,366", "2,104"),
            ("Games", "topic-en-5134", "topic-ru-10646", "25,917", "4,310"),
            ("Science", "topic-en-4650", "topic-ru-8474", "50,073", "6,544"),
            ("Sport", "topic-en-23976719", "topic-ru-7963", "11,121", "3,211"),
        )
        assert cross_links.count() == len(subject_cases)
        for idx, (subject, left, right, left_count, right_count) in enumerate(subject_cases):
            cross = cross_links.nth(idx)
            assert cross.is_visible() and subject in subjects_tab.locator(
                ".m1-subject-pair h4").nth(idx).inner_text()
            bounds = cross.evaluate("""(el) => {
                const r = el.getBoundingClientRect();
                return {height:r.height, width:r.width};
            }""")
            assert bounds["height"] >= 44 and bounds["width"] > 0, (subject, bounds)
            assert "not" in cross.inner_text().lower()
            route = cross.get_attribute("href")
            assert route.endswith("#curated-compare")
            assert f"a={left}&b={right}" in route
            detail_tab = context.new_page()
            detail_tab.on("pageerror", lambda e: errors.append(str(e)))
            response = detail_tab.goto(address + route, wait_until="load", timeout=16000)
            assert response and response.status == 200
            detail_tab.locator("#curated-compare-results").wait_for(
                state="visible", timeout=18000)
            assert detail_tab.locator("#curated-compare-a").input_value() == left
            assert detail_tab.locator("#curated-compare-b").input_value() == right
            assert detail_tab.locator("#curated-compare-weeks tbody tr").count() == 5
            last_week = detail_tab.locator("#curated-compare-weeks tbody tr").last.inner_text()
            assert left_count in last_week and right_count in last_week, (subject, last_week)
            assert detail_tab.locator("#curated-compare-days tbody tr").count() == 35
            no_overflow(detail_tab)
            if subject in ("Books", "Science"):
                detail_tab.reload(wait_until="load", timeout=16000)
                detail_tab.locator("#curated-compare-results").wait_for(
                    state="visible", timeout=18000)
                assert detail_tab.locator("#curated-compare-a").input_value() == left
                assert detail_tab.locator("#curated-compare-b").input_value() == right
            detail_tab.close()
        no_overflow(subjects_tab)
        subjects_tab.close()

        # Earlier shortcut interaction intentionally moved focus and changed
        # the fragment. Revisit the original entry point before asserting its
        # first Tab stop, as a new visitor would.
        fresh = page.goto(address, wait_until="load", timeout=16000)
        assert fresh and fresh.status == 200
        cards(page)
        page.keyboard.press("Tab")
        assert page.evaluate('document.activeElement.classList.contains("skip")')
        # The new current-atlas entry adds a keyboard-stop before the older
        # history examples. Still require a genuinely reachable discovery card.
        for _ in range(40):
            page.keyboard.press("Tab")
            if page.evaluate('document.activeElement.classList.contains("card")'):
                break
        else:
            raise AssertionError("No keyboard discovery")
        page.keyboard.press("Tab")
        page.keyboard.press("Tab")
        assert "Chess" in page.evaluate("document.activeElement.innerText")
        page.keyboard.press("Enter")
        assert page.locator("#detail-title").inner_text() == "Chess"
        assert page.locator("#history tr").count() == 35
        assert "19,804" in page.locator("#detail-summary").inner_text()
        assert page.evaluate("document.activeElement.id") == "detail-title"
        no_overflow(page)
        page.screenshot(path=str(pictures / f"{width}-detail.png"), full_page=True)

        assert not page.locator("#compare-table").is_visible()
        assert not page.locator("#compare-scroll-hint").is_visible()
        page.locator("#copy").focus()
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.id") != "compare-table"
        page.locator("#compare-select").select_option("5")
        assert page.locator("#compare-table").is_visible()
        assert page.locator("#compare-scroll-hint").is_visible()
        assert page.locator("#compare-table tbody tr").count() == 5
        page.locator("#copy").focus()
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.id") == "compare-table"
        assert page.locator("#compare-table").evaluate("el => el.matches(\u0027:focus-visible\u0027)")
        page.locator("#compare-select").select_option("")
        assert not page.locator("#compare-table").is_visible()
        assert not page.locator("#compare-scroll-hint").is_visible()
        assert page.locator("#compare-table tbody tr").count() == 0
        assert page.locator("#compare-daily table").count() == 0
        assert "c" not in dict(parse_qsl(urlsplit(page.url).query))
        page.locator("#compare-select").select_option("5")
        assert page.locator("#compare-table").is_visible()
        assert page.locator("#compare-table tbody tr").count() == 5
        shared = page.url
        q = dict(parse_qsl(urlsplit(shared).query))
        assert (q.get("ds"), q.get("m"), q.get("w")) == (
            "d02-20261018-084126", "v0-empirical-35d", "20260811-20260914")
        assert (q.get("ed"), q.get("s"), q.get("c")) == (
            "en.wikipedia.org", "2", "5")
        assert urlsplit(shared).path == "/Dayflare/" and shared.endswith("#comparison")
        page.locator("#copy").click()
        page.wait_for_function(
            "!document.querySelector('#share-fallback').hidden || "
            "document.querySelector('#share-state').textContent.includes('link copied')",
            timeout=6500)
        if page.locator("#share-fallback").is_visible():
            assert page.locator("#share-url").input_value() == shared
        no_overflow(page)
        page.screenshot(path=str(pictures / f"{width}-comparison.png"), full_page=True)
        page.reload(wait_until="load", timeout=16000)
        page.locator("#comparison").wait_for(timeout=18000)
        assert page.locator("#detail-title").inner_text() == "Chess"
        assert page.locator("#compare-select").input_value() == "5"
        assert page.locator("#compare-table").is_visible()
        assert page.locator("#compare-scroll-hint").is_visible()
        assert page.locator("#compare-table tbody tr").count() == 5
        assert page.url == shared

        page.goto(changed_query(shared, "ds", "unknown-dataset"), wait_until="load")
        page.locator("#retry").wait_for(timeout=18000)
        assert page.locator("#status.error").is_visible()
        assert page.locator(".card").count() == 0 and page.locator("#copy").is_disabled()
        page.locator("#retry").focus()
        page.keyboard.press("Enter")
        cards(page)
        assert page.evaluate("document.activeElement.id") == "query"
        assert page.locator("#query").evaluate("el => el.matches(':focus-visible')")
        assert not page.locator("#retry").is_visible()
        page.keyboard.type("Chess")
        assert page.locator("#query").input_value() == "Chess"
        assert page.locator("#cards .card h3").all_text_contents() == ["Chess"]
        assert dict(parse_qsl(urlsplit(page.url).query))["q"] == "Chess"
        page.locator("#query").fill("")
        cards(page)
        default_order = page.locator("#cards .card h3").all_text_contents()
        assert page.locator("#order").input_value() == "magnitude"
        page.locator("#order").select_option("volume")
        page.locator("#edition").select_option("ru.wikipedia.org")
        page.locator("#subject").select_option("culture/literature")
        page.locator("#query").fill("unavailable-subject")
        assert page.locator("#empty").is_visible() and page.locator(".card").count() == 0
        assert dict(parse_qsl(urlsplit(page.url).query))["o"] == "volume"
        page.locator("#clear").click()
        cards(page)
        assert page.locator("#order").input_value() == "magnitude"
        assert page.locator("#edition").input_value() == "all"
        assert page.locator("#subject").input_value() == "all"
        assert page.locator("#query").input_value() == ""
        assert page.locator("#cards .card h3").all_text_contents() == default_order
        assert not {"o", "e", "sub", "q"} & dict(parse_qsl(urlsplit(page.url).query)).keys()
        reset_url = page.url
        page.reload(wait_until="load", timeout=16000)
        cards(page)
        assert page.url == reset_url
        assert page.locator("#order").input_value() == "magnitude"
        assert page.locator("#cards .card h3").all_text_contents() == default_order
        no_overflow(page)
        assert not errors, errors
        page.screenshot(path=str(pictures / f"{width}-recovery.png"), full_page=True)

        # M0 is an English document, but title-only headings follow the
        # recorded article edition, including after selection and reload.
        language_tab = context.new_page()
        language_tab.on("pageerror", lambda e: errors.append(str(e)))
        language_tab.goto(address, wait_until="load", timeout=16000)
        cards(language_tab)
        assert language_tab.locator("html").get_attribute("lang") == "en"
        headings = language_tab.locator("#cards .card h3")
        assert headings.count() == 6
        for card in language_tab.locator("#cards .card").all():
            edition = card.locator(".tag").inner_text().split(" · ")[0]
            assert edition in ("EN", "RU")
            assert card.locator("h3").get_attribute("lang") == edition.lower()
        for edition, lang in (("ru.wikipedia.org", "ru"), ("en.wikipedia.org", "en")):
            language_tab.locator("#edition").select_option(edition)
            card = language_tab.locator("#cards .card").first
            title = card.locator("h3").inner_text()
            card.click()
            detail = language_tab.locator("#detail-title")
            assert detail.inner_text() == title
            assert detail.get_attribute("lang") == lang
            language_tab.reload(wait_until="load", timeout=16000)
            detail.wait_for(state="visible", timeout=18000)
            assert detail.inner_text() == title
            assert detail.get_attribute("lang") == lang
            other_lang = "en" if lang == "ru" else "ru"
            options = language_tab.locator("#compare-select option")
            other = next(option for option in options.all()
                         if option.inner_text().startswith(other_lang.upper() + " · "))
            other_title = other.inner_text().split(" — ", 1)[1]
            language_tab.locator("#compare-select").select_option(other.get_attribute("value"))
            for reload in (False, True):
                if reload:
                    language_tab.reload(wait_until="load", timeout=16000)
                language_tab.locator("#compare-table table").wait_for(timeout=18000)
                for table_id, rows in (("compare-table", 5), ("compare-daily", 35)):
                    table = language_tab.locator(f"#{table_id} table")
                    assert table.locator("tbody tr").count() == rows
                    for selector in ("caption span", "thead th span"):
                        names = table.locator(selector)
                        assert names.count() == 2
                        assert names.all_text_contents() == [title, other_title]
                        assert [n.get_attribute("lang") for n in names.all()] == [lang, other_lang]
                    assert table.locator("thead th").all_text_contents()[1:] == [
                        f"{title} ({lang.upper()})", f"{other_title} ({other_lang.upper()})"]
                no_overflow(language_tab)
        language_tab.close()
        assert not errors, errors

        # Exercise the real served homepage in its expanded discovery state.
        # The previous overview capture contains only the collapsed summary.
        disclosure = page.locator("#m1-subject-quicklinks")
        hero_heading = page.locator(".hero-copy h1")
        hero_closed_y = hero_heading.evaluate("(el) => el.getBoundingClientRect().top + window.scrollY")
        summary = disclosure.locator("summary")
        assert disclosure.get_attribute("open") is None
        summary.focus()
        assert page.evaluate("document.activeElement === document.querySelector('#m1-subject-quicklinks > summary')")
        page.keyboard.press("Enter")
        assert disclosure.get_attribute("open") is not None
        assert disclosure.locator(".m1-subject-pair").count() == 5
        subjects = disclosure.locator("a.m1-subject-item[data-m1-detail]")
        assert subjects.count() == 10
        assert len({item.get_attribute("data-m1-detail") for item in subjects.all()}) == 10
        for pair in disclosure.locator(".m1-subject-pair").all():
            assert [item.inner_text() for item in pair.locator(".m1-subject-edition").all()] == ["EN", "RU"]
        for item in subjects.all():
            assert item.is_visible()
            assert item.get_attribute("href") == primary.get_attribute("href")
            assert "requests" in item.locator(".m1-subject-delta").inner_text()
            assert item.evaluate("(el) => el.getBoundingClientRect().height >= 44")
        # Native same-page navigation works with no JS handlers: real keyboard
        # activation, hash restoration, focus and all five fixed subject anchors.
        jump_links = disclosure.locator(".m1-subject-jumps a")
        assert jump_links.count() == 5
        for index, slug in enumerate(("books", "culture", "games", "science", "sport")):
            assert jump_links.nth(index).get_attribute("href") == f"#m1-subject-{slug}"
            assert disclosure.locator(f"h4#m1-subject-{slug}").count() == 1
            assert jump_links.nth(index).evaluate("(el) => el.getBoundingClientRect().height >= 44")
        jump_links.nth(3).focus()
        assert page.evaluate("document.activeElement === document.querySelector('.m1-subject-jumps a[href=\"#m1-subject-science\"]')")
        page.keyboard.press("Enter")
        assert urlsplit(page.url).fragment == "m1-subject-science"
        assert disclosure.locator("#m1-subject-science").is_visible()
        assert disclosure.get_attribute("open") is not None
        summary.focus()  # Restore the disclosure keyboard target before closing.

        # An expanded desktop sidebar must not push the headline below the fold.
        # Document coordinates avoid the scroll caused by keyboard focusing <summary>.
        if width == 1280:
            hero_open_y = hero_heading.evaluate("(el) => el.getBoundingClientRect().top + window.scrollY")
            assert hero_open_y <= hero_closed_y + 12, (hero_closed_y, hero_open_y)
            assert hero_open_y < 420, hero_open_y
        no_overflow(page)
        page.screenshot(path=str(pictures / f"{width}-subjects-open.png"), full_page=True)
        page.keyboard.press("Enter")
        assert disclosure.get_attribute("open") is None
        # No lasting change to the collapsed desktop layout after closing.
        if width == 1280:
            hero_closed_again_y = hero_heading.evaluate("(el) => el.getBoundingClientRect().top + window.scrollY")
            assert abs(hero_closed_again_y - hero_closed_y) <= 2, (hero_closed_y, hero_closed_again_y)
        assert not errors, errors
        print(f"PASS real HTTP {width}px: keyboard/detail/compare/share/empty/retry/expanded subjects", flush=True)
    finally:
        context.close()


def identity_view(browser, address, width, pictures):
    # This is an archived current-page identity slice, not M0 pageview history.
    context = browser.new_context(viewport={"width": width, "height": 820},
                                  reduced_motion="reduce", java_script_enabled=False)
    try:
        page = context.new_page()
        response = page.goto(address + "identities-m1-20261024.html",
                             wait_until="load", timeout=16000)
        assert response and response.status == 200
        assert page.locator("article[data-page-ref]").count() == 20
        assert page.locator(".different").count() == 2
        assert page.locator("a[href='identities-m1-20261024.json']").count() == 1
        page.locator("#en-5134 summary").focus()
        page.keyboard.press("Enter")
        assert page.locator("#en-5134 details").get_attribute("open") is not None
        assert page.locator("#en-5134").get_by_text("Q718", exact=False).count() >= 1
        no_overflow(page)
        page.screenshot(path=str(pictures / f"{width}-identity.png"), full_page=True)
        print(f"PASS real local HTTP {width}px: 20 IDs, no-JS, keyboard evidence and no overflow", flush=True)
    finally:
        context.close()



def cross_subject_view(browser, address, width, pictures):
    """Real HTTP/Chromium acceptance of the four source-bound no-JS histories."""
    context = browser.new_context(viewport={"width": width, "height": 820},
                                  reduced_motion="reduce", java_script_enabled=False)
    try:
        page = context.new_page()
        response = page.goto(address + "m1-cross-subject-20261025.html",
                             wait_until="load", timeout=16000)
        assert response and response.status == 200
        assert page.locator('article.series').count() == 4
        assert page.locator('tr[data-series]').count() == 140
        assert page.locator('a[href^="https://wikimedia.org/api/"]').count() == 4
        assert page.locator('#cinema-en .metric').inner_text() == '392'
        assert page.locator('#games-en .metric').inner_text() == '17,239'
        assert page.locator('meta[name="dayflare-dataset"]').get_attribute('content') == 'm1-cross-subject-title-20261025'
        assert 'Historical titles, not stable page IDs.' in page.locator('.notice').inner_text()
        page.locator('#games-ru-table summary').focus()
        page.keyboard.press("Enter")
        assert page.locator('#games-ru-table').get_attribute('open') is not None
        assert page.locator('tr[data-series="games-ru"]').count() == 35
        no_overflow(page)
        page.screenshot(path=str(pictures / f"{width}-cross-subject.png"), full_page=True)
        print(f"PASS real HTTP {width}px: four histories, 140 exact days, no-JS keyboard and no overflow", flush=True)
    finally:
        context.close()


def curated_20_view(browser, address, width, pictures):
    """Full 20-series real HTTP and no-JS visitor acceptance, plus exact share anchor."""
    context = browser.new_context(viewport={"width": width, "height": 820},
                                  reduced_motion="reduce", java_script_enabled=False)
    try:
        page = context.new_page()
        response = page.goto(address + "m1-curated-20261023.html",
                             wait_until="load", timeout=16000)
        assert response and response.status == 200
        assert page.locator('article.topic').count() == 20
        assert page.locator('article.topic tbody tr').count() == 700
        assert page.locator('a[href^="https://wikimedia.org/api/"]').count() == 20
        assert page.locator('meta[name="dayflare-dataset"]').get_attribute('content') == 'm1-curated-20261023-d96477427ece'
        assert page.locator('#topic-en-3921 .topic-metric strong').inner_text() == '37,759'
        assert page.locator('#topic-en-5134 .topic-metric strong').inner_text() == '25,917'
        assert page.locator('a[href="#subject-books"]').count() == 1
        assert "not representative" in page.locator('main').inner_text().lower()
        no_overflow(page)
        page.screenshot(path=str(pictures / f"{width}-curated.png"), full_page=True)
        detail = page.locator('#topic-en-3921 .history')
        detail.locator('summary').focus()
        page.keyboard.press("Enter")
        assert detail.get_attribute('open') is not None
        assert detail.locator('tbody tr').count() == 35
        assert '20' in page.locator('#topic-en-3921').inner_text()
        no_overflow(page)
        page.screenshot(path=str(pictures / f"{width}-curated-detail.png"), full_page=True)
    finally:
        context.close()
    interactive = browser.new_context(viewport={"width": width, "height": 820},
                                      reduced_motion="reduce")
    try:
        page = interactive.new_page()
        page.goto(address + "m1-curated-20261023.html#topic-en-3921",
                  wait_until="load", timeout=16000)
        assert page.locator('#topic-en-3921 .history').get_attribute('open') is not None
        assert page.locator('#topic-en-3921 .history tbody tr').count() == 35
        controls = page.locator('[data-curated-explorer]')
        controls.wait_for(state="visible", timeout=10000)
        visible = page.locator('article.topic:visible')
        assert visible.count() == 20
        assert "20 of 20" in page.locator('#curated-count').inner_text()
        # Real key-by-key multiword entry: the space must survive an input
        # event so the next word does not join the previous one. A pasted
        # complete string would miss this regression.
        search = page.locator('#curated-query')
        search.focus()
        search.press_sequentially('Basketball ')
        assert search.input_value() == 'Basketball ', 'typing erased a trailing separator'
        search.press_sequentially('en.wikipedia')
        assert search.input_value() == 'Basketball en.wikipedia'
        assert visible.count() == 1
        assert page.locator('#topic-en-3921').is_visible()
        expected_query = {'ds': 'm1-curated-20261023-d96477427ece',
                          'q': 'Basketball en.wikipedia'}
        assert dict(parse_qsl(urlsplit(page.url).query)) == expected_query
        page.locator('#curated-share').click()
        assert page.locator('#curated-share-fallback').is_visible()
        shared = page.locator('#curated-share-url').input_value()
        assert dict(parse_qsl(urlsplit(shared).query)) == expected_query
        page.goto(shared, wait_until='load', timeout=16000)
        controls.wait_for(state='visible')
        assert search.input_value() == 'Basketball en.wikipedia'
        assert visible.count() == 1
        search.fill('')
        page.locator('#curated-query').fill('Футбол')
        page.locator('#curated-edition').select_option('ru.wikipedia')
        page.locator('#curated-subject').select_option('sport')
        assert visible.count() == 1
        assert page.locator('#topic-ru-7963').is_visible()
        assert '1 of 20' in page.locator('#curated-count').inner_text()
        assert not page.locator('#subject-culture').is_visible()
        assert urlsplit(page.url).path == '/Dayflare/m1-curated-20261023.html'
        assert dict(parse_qsl(urlsplit(page.url).query)) == {
            'ds': 'm1-curated-20261023-d96477427ece',
            'q': 'Футбол', 'edition': 'ru.wikipedia', 'subject': 'sport'}
        no_overflow(page)
        page.screenshot(path=str(pictures / f"{width}-curated-filtered.png"), full_page=True)
        page.locator('#curated-share').click()
        assert page.locator('#curated-share-fallback').is_visible()
        assert 'not a public website' in page.locator('#curated-share-status').inner_text()
        assert '#discover' in page.locator('#curated-share-url').input_value()
        page.reload(wait_until='load')
        controls.wait_for(state='visible')
        assert page.locator('#curated-query').input_value() == 'Футбол'
        assert page.locator('#curated-edition').input_value() == 'ru.wikipedia'
        assert visible.count() == 1
        page.locator('#curated-query').fill('nothing-matches-this-history')
        assert visible.count() == 0
        assert page.locator('#curated-empty').is_visible()
        page.locator('#curated-reset').focus()
        page.keyboard.press('Enter')
        assert visible.count() == 20
        assert page.locator('#curated-query').input_value() == ''
        assert not page.locator('#curated-empty').is_visible()
        # A real two-title comparison uses the same 35 verified daily rows and UTC windows.
        page.locator('#curated-compare-a').select_option('topic-en-3921')
        page.locator('#curated-compare-b').select_option('topic-en-5134')
        assert page.locator('#curated-compare-results').is_visible()
        assert 'Exact 35-day comparison' in page.locator('#curated-compare-status').inner_text()
        assert page.locator('#curated-compare-weeks tbody tr').count() == 5
        assert page.locator('#curated-compare-weeks thead th').nth(1).inner_text() == 'Basketball (EN)'
        assert page.locator('#curated-compare-weeks thead th').nth(2).inner_text() == 'Chess (EN)'
        assert page.locator('#curated-compare-weeks tbody td').count() == 20
        assert page.locator('#curated-compare-weeks tbody td').first.inner_text().replace(',', '').isdigit()
        assert 'weekly Δ' in page.locator('#curated-compare-weeks thead th').nth(3).inner_text()
        week_rows = page.locator('#curated-compare-weeks tbody tr')
        assert week_rows.nth(0).locator('td').all_inner_texts()[2:] == ['—', '—']
        for i in range(1, 5):
            before = [int(t.replace(',', '')) for t in week_rows.nth(i - 1).locator('td').all_inner_texts()[:2]]
            after = [int(t.replace(',', '')) for t in week_rows.nth(i).locator('td').all_inner_texts()[:2]]
            expected = [('+' if v > 0 else '−' if v < 0 else '') + f'{abs(v):,}'
                        for v in (after[0] - before[0], after[1] - before[1])]
            assert week_rows.nth(i).locator('td').all_inner_texts()[2:] == expected
        weekly_region = page.locator('#curated-compare-weeks').locator('..')
        assert weekly_region.get_attribute('tabindex') == '0'
        assert weekly_region.get_attribute('role') == 'region'
        weekly_region.focus()
        assert weekly_region.evaluate('(el) => document.activeElement === el')
        if width <= 390:
            assert weekly_region.evaluate('(el) => el.scrollWidth > el.clientWidth'), 'weekly table should scroll inside mobile region'
            assert page.locator('#curated-compare-weeks').evaluate(
                '(element) => element.scrollWidth <= element.clientWidth + 1'), 'weekly table clipped on mobile'
        assert page.locator('#curated-compare-days tbody tr').count() == 35
        # Closed <details> retains DOM rows, but visible inner_text() is empty until expanded.
        daily_details = page.locator('#curated-compare-results details')
        daily_details.locator('summary').focus()
        page.keyboard.press('Enter')
        assert daily_details.get_attribute('open') is not None
        assert page.locator('#curated-compare-days tbody tr').first.locator('th').inner_text() == '2026-09-19'
        assert page.locator('#curated-compare-days tbody tr').last.locator('th').inner_text() == '2026-10-23'
        page.keyboard.press('Enter')
        assert daily_details.get_attribute('open') is None
        assert dict(parse_qsl(urlsplit(page.url).query)) == {
            'ds': 'm1-curated-20261023-d96477427ece',
            'a': 'topic-en-3921', 'b': 'topic-en-5134'}
        assert urlsplit(page.url).fragment == 'curated-compare'
        no_overflow(page)
        page.screenshot(path=str(pictures / f"{width}-curated-compare.png"), full_page=True)
        page.locator('#curated-share').click()
        assert page.locator('#curated-share-fallback').is_visible()
        assert 'a=topic-en-3921' in page.locator('#curated-share-url').input_value()
        assert urlsplit(page.locator('#curated-share-url').input_value()).fragment == 'curated-compare'
        page.reload(wait_until='load')
        page.wait_for_function("document.activeElement && document.activeElement.id === 'curated-compare-heading'", timeout=5000)
        assert page.locator('#curated-compare').evaluate(
            '(el) => { const r = el.getBoundingClientRect(); return r.top >= -2 && r.top < innerHeight; }'), \
            'restored comparison is not in the first viewport'
        assert page.locator('#curated-compare-a').input_value() == 'topic-en-3921'
        assert page.locator('#curated-compare-b').input_value() == 'topic-en-5134'
        assert page.locator('#curated-compare-days tbody tr').count() == 35
        page.locator('#curated-compare-b').select_option('topic-en-3921')
        assert not page.locator('#curated-compare-results').is_visible()
        assert 'different histories' in page.locator('#curated-compare-status').inner_text()
        # A filtered version-bound fragment cannot point to a hidden topic/subject.
        filtered_url = (address + 'm1-curated-20261023.html'
                        '?ds=m1-curated-20261023-d96477427ece'
                        '&edition=ru.wikipedia&subject=sport')
        page.goto(filtered_url + '#topic-ru-7963', wait_until='load')
        assert not page.locator('#curated-incompatible').is_visible()
        assert page.locator('#topic-ru-7963').is_visible()
        assert page.locator('article.topic:visible').count() == 2
        # Same-document hash navigation must also reject an inconsistent target.
        page.evaluate("location.hash = '#topic-en-5973'")
        page.locator('#curated-incompatible').wait_for(state='visible')
        assert not page.locator('[data-curated-explorer]').is_visible()
        assert page.locator('#curated-canonical').get_attribute('href').endswith(
            '/Dayflare/m1-curated-20261023.html')
        page.goto(filtered_url + '#subject-culture', wait_until='load')
        page.locator('#curated-incompatible').wait_for(state='visible')
        page.goto(filtered_url + '#subject-sport', wait_until='load')
        page.locator('#curated-incompatible').wait_for(state='hidden')
        assert page.locator('#topic-ru-7963').is_visible()
        page.goto(filtered_url + '#topic-en-999999', wait_until='load')
        page.locator('#curated-incompatible').wait_for(state='visible')
        no_overflow(page)
        page.goto(address + 'm1-curated-20261023.html?ds=m1-curated-20261023-d96477427ece'
                  '&a=topic-en-3921&b=topic-en-999999', wait_until='load')
        assert page.locator('#curated-incompatible').is_visible()
        assert not page.locator('#curated-compare').is_visible()
        page.goto(address + 'm1-curated-20261023.html?ds=unrecognized', wait_until='load')
        assert page.locator('#curated-incompatible').is_visible()
        assert not page.locator('[data-curated-explorer]').is_visible()
        assert visible.count() == 20
        assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")
        print(f"PASS real HTTP {width}px: 20 measured histories, 700 rows, exact paired comparison, no-JS, filters/share/version guards", flush=True)
    finally:
        interactive.close()


def identity_explorer(browser, address, width, pictures):
    """Exercise the real JavaScript search on the exact staged HTTP release."""
    context = browser.new_context(viewport={"width": width, "height": 820},
                                  reduced_motion="reduce")
    try:
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        response = page.goto(address + "identities-m1-20261024.html",
                             wait_until="load", timeout=16000)
        assert response and response.status == 200
        page.locator("[data-identity-explorer]").wait_for(state="visible", timeout=18000)
        shown = page.locator("article.card[data-page-ref]:visible")
        assert shown.count() == 20
        assert "20 of 20" in page.locator("#identity-result-count").inner_text()
        assert not page.locator("#identity-no-results").is_visible()
        no_overflow(page)

        page.locator("#identity-query").fill("Q718")
        assert shown.count() == 2
        assert page.locator("#en-5134").is_visible()
        assert page.locator("#ru-10646").is_visible()
        page.locator('input[name="identity-edition"][value="ru"]').check()
        assert shown.count() == 1 and page.locator("#ru-10646").is_visible()
        assert not page.locator("#en-5134").is_visible()
        assert "1 of 20" in page.locator("#identity-result-count").inner_text()
        shared = page.url
        assert urlsplit(shared).path == "/Dayflare/identities-m1-20261024.html"
        assert dict(parse_qsl(urlsplit(shared).query)) == {"q": "Q718", "edition": "ru"}
        assert page.locator("#games").is_visible()
        assert not page.locator("#culture").is_visible()
        no_overflow(page)
        page.screenshot(path=str(pictures / f"{width}-identity-filtered.png"), full_page=True)
        # HTTP localhost is a preview, never a live public URL: fail open to
        # an explicitly labelled, keyboard-selectable link rather than fake copy.
        page.locator("#identity-share").click()
        share_box = page.locator("#identity-share-url")
        assert page.locator("#identity-share-fallback").is_visible()
        assert "not a public website" in page.locator("#identity-share-status").inner_text()
        share_url = share_box.input_value()
        assert urlsplit(share_url).path == "/Dayflare/identities-m1-20261024.html"
        assert urlsplit(share_url).fragment == "subjects"
        assert dict(parse_qsl(urlsplit(share_url).query)) == {"q": "Q718", "edition": "ru"}
        assert page.evaluate("document.activeElement.id") == "identity-share-url"
        assert share_box.get_attribute("readonly") is not None
        no_overflow(page)

        restored = context.new_page()
        try:
            restored.goto(shared, wait_until="load", timeout=16000)
            restored.locator("[data-identity-explorer]").wait_for(state="visible")
            assert restored.locator("#identity-query").input_value() == "Q718"
            assert restored.locator('input[name="identity-edition"][value="ru"]').is_checked()
            assert restored.locator("article.card[data-page-ref]:visible").count() == 1
            assert restored.locator("#ru-10646").is_visible()
        finally:
            restored.close()

        page.locator("#identity-query").fill("no-such-observed-identity-999999")
        assert not page.locator("#identity-share-fallback").is_visible()
        assert not page.locator("#identity-share-status").inner_text()
        assert shown.count() == 0
        assert page.locator("#identity-no-results").is_visible()
        assert "0 of 20" in page.locator("#identity-result-count").inner_text()
        assert not page.locator("#games").is_visible()
        no_overflow(page)
        page.screenshot(path=str(pictures / f"{width}-identity-empty.png"), full_page=True)

        page.locator("#identity-reset").click()
        assert page.locator("#identity-query").input_value() == ""
        assert page.locator('input[name="identity-edition"][value="all"]').is_checked()
        assert shown.count() == 20
        assert not page.locator("#identity-no-results").is_visible()
        assert page.evaluate("document.activeElement.id") == "identity-query"
        assert "q" not in dict(parse_qsl(urlsplit(page.url).query))
        assert "edition" not in dict(parse_qsl(urlsplit(page.url).query))
        assert not errors, errors
        no_overflow(page)
        print(f"PASS real HTTP {width}px: identity JS search/QID/edition/share/empty/reset/focus", flush=True)
    finally:
        context.close()


def extra_states(browser, address, root, pictures):
    nojs = browser.new_context(viewport={"width": 390, "height": 820},
                               java_script_enabled=False, reduced_motion="reduce")
    try:
        page = nojs.new_page()
        page.goto(address, wait_until="load", timeout=16000)
        assert page.locator(".nojs-topic").count() == 6
        assert page.locator(".nojs-topic tbody tr").count() == 210
        page.locator(".nojs-topic summary").nth(2).focus()
        page.keyboard.press("Enter")
        assert page.locator(".nojs-topic").nth(2).get_attribute("open") is not None
        # With JavaScript disabled, subject navigation still follows native
        # fragment anchors rather than relying on the interactive M0 app.
        subject_disclosure = page.locator("#m1-subject-quicklinks")
        shortcut = page.locator('.m1-subject-shortcuts a[href="#m1-subject-sport"]')
        assert shortcut.count() == 1 and shortcut.is_visible()
        assert subject_disclosure.get_attribute("open") is None
        shortcut.focus()
        page.keyboard.press("Enter")
        assert urlsplit(page.url).fragment == "m1-subject-sport"
        assert subject_disclosure.get_attribute("open") is not None  # Native reveal, no JS.
        assert subject_disclosure.locator("#m1-subject-sport").is_visible()
        subject_disclosure.locator("summary").focus()
        page.keyboard.press("Enter")  # Collapse and reopen via native disclosure.
        assert subject_disclosure.get_attribute("open") is None
        page.keyboard.press("Enter")
        assert subject_disclosure.get_attribute("open") is not None
        jump = subject_disclosure.locator('a[href="#m1-subject-sport"]')
        assert jump.count() == 1 and jump.is_visible()
        jump.focus()
        page.keyboard.press("Enter")
        assert urlsplit(page.url).fragment == "m1-subject-sport"
        assert subject_disclosure.locator("#m1-subject-sport").is_visible()
        no_overflow(page)
        page.screenshot(path=str(pictures / "390-nojs.png"), full_page=True)
    finally:
        nojs.close()

    # Fault injection only against the disposable staged source.
    file = root / "Dayflare" / ARCHIVE
    parked = file.with_suffix(".zip.staged-404")
    context = browser.new_context(viewport={"width": 390, "height": 820}, reduced_motion="reduce")
    try:
        file.rename(parked)
        try:
            page = context.new_page()
            page.goto(address, wait_until="load", timeout=16000)
            page.locator("#retry").wait_for(timeout=18000)
            assert page.locator("#status.error").is_visible()
            assert page.locator(".card").count() == 0 and page.locator("#edition").is_disabled()
            page.screenshot(path=str(pictures / "390-missing-data.png"), full_page=True)
            page.locator("#retry").focus()
            page.keyboard.press("Enter")  # Still missing: retain keyboard access to retry.
            page.locator("#retry").wait_for(state="visible", timeout=18000)
            page.wait_for_function("document.activeElement.id === 'retry'")
            assert page.locator("#retry").evaluate("el => el.matches(':focus-visible')")
            assert page.locator("#status.error").is_visible()
            assert page.locator(".card").count() == 0
        finally:
            parked.rename(file)
        page.keyboard.press("Enter")
        cards(page)
        page.wait_for_function("document.activeElement.id === 'query'")
        assert page.locator("#query").evaluate("el => el.matches(':focus-visible')")
        assert not page.locator("#retry").is_visible()
        no_overflow(page)

        # Deep retries must not re-run the initial-navigation focus callback.
        # Derive exact version-bound URLs from the measured snapshot itself.
        page.locator("#cards .card").first.click()
        detail_url = page.url
        second = page.locator("#compare-select option").nth(1).get_attribute("value")
        assert second
        page.locator("#compare-select").select_option(second)
        pair_url = page.url
        assert urlsplit(detail_url).fragment == "detail"
        assert urlsplit(pair_url).fragment == "comparison"

        page.close()
        transport = {"mode": "fail"}
        held = []
        failures = []

        def intercept_source(route):
            if transport["mode"] == "fail":
                failures.append(route.request.url)
                route.fulfill(status=404, body="Synthetic staged retry failure")
            elif transport["mode"] == "hold":
                held.append(route)
            else:
                route.continue_()

        for url, heading in ((detail_url, "detail-title"), (pair_url, "compare-title")):
            for move_focus in (False, True):
                # Each trial needs a new document, not a same-document
                # fragment navigation that leaves the loaded snapshot intact.
                transport["mode"] = "fail"
                failures.clear()
                assert not held
                page = context.new_page()
                page.route("**/" + ARCHIVE, intercept_source)
                response = page.goto(url, wait_until="load", timeout=16000)
                assert response and response.status == 200
                page.locator("#retry").wait_for(state="visible", timeout=18000)
                assert failures == [address + ARCHIVE], failures
                assert page.locator("#status.error").is_visible()
                assert page.locator("#cards .card").count() == 0
                transport["mode"] = "hold" if move_focus else "pass"
                page.locator("#retry").focus()
                page.keyboard.press("Enter")
                if move_focus:
                    page.locator("#retry").wait_for(state="hidden")
                    page.locator("#source-feedback").focus()
                    assert page.evaluate("document.activeElement.id") == "source-feedback"
                    # Dispatch the intercepted request, then let it reach the
                    # unchanged, real staged HTTP fixture.
                    for _ in range(40):
                        if held:
                            break
                        page.wait_for_timeout(50)
                    assert len(held) == 1
                    held.pop().continue_()
                    transport["mode"] = "pass"
                cards(page)
                page.locator("#" + heading).wait_for(state="visible")
                # The old bug occurs *after* the retry promise settles,
                # in restore(true)'s next-animation-frame callback.
                page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
                assert page.evaluate("document.activeElement.id") == (
                    "source-feedback" if move_focus else heading)
                assert page.url == url
                assert page.locator("#history tr").count() == 35
                assert page.locator("#compare-table tbody tr").count() == (
                    5 if heading == "compare-title" else 0)
                assert not page.locator("#retry").is_visible()
                no_overflow(page)
                page.unroute("**/" + ARCHIVE, intercept_source)
                page.close()
    finally:
        context.close()



def hosted_m1_entry_guard(browser, members, address):
    """Simulate a Pages hostname with actual WebCrypto on secure loopback HTTP.

    The accepted M1 HTML is not bundled in M0: use a clearly synthetic body
    with a test-local digest. No public Pages HTTP or source validity is claimed.
    """
    import re

    html = members["index.html"].decode("utf-8")
    script = members["app.js"].decode("utf-8")
    start = "  const latestAtlas = $('latest-atlas');"
    stop = "  const ui = ["
    assert script.count(start) == script.count(stop) == 1
    hosted = script[script.index(start):script.index(stop)]
    # Shadow only the hostname/path for this bounded browser simulation.
    # No external host is requested or presented as LIVE_VERIFIED.
    hosted = (
        "(() => { 'use strict'; const METHOD = 'v0-empirical-35d';"
        "const $ = id => document.getElementById(id);"
        "const location = {hostname:'drevendev.github.io',pathname:'/Dayflare/'};"
        + hosted + "})();"
    )
    # Exercise the production abort contract without an 8-second test delay.
    assert hosted.count('const M1_GATE_TIMEOUT_MS = 8000;') == 1
    hosted = hosted.replace('const M1_GATE_TIMEOUT_MS = 8000;',
                            'const M1_GATE_TIMEOUT_MS = 150;')
    script_tag = '<script src="app.js" defer></script>'
    assert html.count(script_tag) == 1
    html = html.replace(script_tag, "")
    sample_html = "<!doctype html><html><body>synthetic M1 gate fixture</body></html>"
    sample_digest = hashlib.sha256(sample_html.encode("utf-8")).hexdigest()
    assert len(re.findall(r'data-html-sha256="[0-9a-f]{64}"', html)) == 1
    html = re.sub(r'data-html-sha256="[0-9a-f]{64}"',
                  'data-html-sha256="' + sample_digest + '"', html, count=1)
    match = re.search(r'<div id="m1-home-evidence"([^>]*)>', html)
    assert match
    attrs = match.group(1)

    def attr(name):
        found = re.search(r'\b' + re.escape(name) + r'="([^"]+)"', attrs)
        assert found, name
        return found.group(1)

    accepted = {
        "dataset_id": attr("data-dataset-id"),
        "html_sha256": attr("data-html-sha256"),
        "observation_end": attr("data-observation-end"),
        "method_version": "v0-empirical-35d",
    }
    wrong = [
        ("dataset", {**accepted, "dataset_id": "different-archive"}),
        ("html-digest", {**accepted, "html_sha256": "0" * 64}),
        ("window", {**accepted, "observation_end": "2026-01-01"}),
        ("method", {**accepted, "method_version": "different-method"}),
    ]
    # name, manifest, manifest status, malformed JSON, HTML status, HTML bytes,
    # MIME, intentionally oversized response body (all synthetic fixtures).
    cases = [
        ("matching-manifest-and-html", accepted, 200, False, 200, sample_html, "text/html; charset=utf-8", False),
        ("matching-manifest-limit", accepted, 200, False, 200, sample_html, "text/html", False),
        ("oversized-manifest", accepted, 200, False, 200, sample_html, "text/html", False),
        ("missing-manifest-stream", accepted, 200, False, 200, sample_html, "text/html", False),
        ("matching-html-foreign-subject-pin", accepted, 200, False, 200, sample_html, "text/html", False),
        ("matching-html-foreign-subject-window", accepted, 200, False, 200, sample_html, "text/html", False),
        ("changed-html", accepted, 200, False, 200, "<html>tampered</html>", "text/html", False),
        ("directory-route-mismatch", accepted, 200, False, 200, sample_html, "text/html", False),
        ("manifest-redirect", accepted, 200, False, 200, sample_html, "text/html", False),
        ("directory-redirect", accepted, 200, False, 200, sample_html, "text/html", False),
        ("missing-html", accepted, 200, False, 404, "Not Found", "text/html", False),
        ("incorrect-mime", accepted, 200, False, 200, sample_html, "text/plain", False),
        ("oversized-html", accepted, 200, False, 200, "", "text/html", True),
    ]
    cases += [(name, item, 200, False, 200, sample_html, "text/html", False)
              for name, item in wrong]
    cases += [("missing-manifest", accepted, 404, False, 200, sample_html, "text/html", False),
              ("invalid-json", accepted, 200, True, 200, sample_html, "text/html", False)]
    # Synthetic network stalls: manifest, a partially read HTML body and a
    # noncompliant response that arrives after AbortSignal has fired.
    cases += [
        ("stalled-manifest", accepted, 200, False, 200, sample_html, "text/html", False),
        ("stalled-html", accepted, 200, False, 200, sample_html, "text/html", False),
        ("late-html", accepted, 200, False, 200, sample_html, "text/html", False),
    ]
    context = browser.new_context(viewport={"width": 390, "height": 760},
                                  reduced_motion="reduce", service_workers="block")
    try:
        for name, manifest, status, malformed, html_status, html_text, mime, large in cases:
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            try:
                # Secure loopback origin provides real crypto.subtle without
                # contacting external Pages; the actual hostname is shadowed.
                page.goto(address + "evidence.html", wait_until="domcontentloaded")
                assert page.evaluate("isSecureContext && !!crypto.subtle")
                page.set_content(html, wait_until="domcontentloaded")
                primary = page.locator("#latest-atlas")
                pinned = primary.get_attribute("href")
                assert pinned.startswith("https://raw.githubusercontent.com/drevendev/Dayflare/")
                # The original two evidence links and ten new subject links
                # must all obey the same pinned-fallback / verified-host contract.
                evidence_links = page.locator("#m1-home-evidence a[data-m1-detail]")
                subject_links = page.locator("#m1-subject-quicklinks a.m1-subject-item[data-m1-detail]")
                links = page.locator("a[data-m1-detail]")
                assert evidence_links.count() == 2
                assert subject_links.count() == 10
                assert links.count() == 12
                # The two evidence cards intentionally repeat two of the ten subjects.
                assert len({link.get_attribute("data-m1-detail") for link in subject_links.all()}) == 10
                assert all(link.get_attribute("href") == pinned for link in links.all())
                # Simulate a refreshed homepage with independently dated subject cards.
                foreign_pin = ("https://raw.githubusercontent.com/drevendev/Dayflare/"
                               + "a" * 40 + "/m1/index.html")
                assert foreign_pin != pinned
                foreign_subjects = name in ("matching-html-foreign-subject-pin",
                                            "matching-html-foreign-subject-window")
                if name == "matching-html-foreign-subject-pin":
                    subject_links.evaluate_all("(links, url) => links.forEach(link => link.setAttribute('href', url))", foreign_pin)
                if name == "matching-html-foreign-subject-window":
                    page.locator("#m1-subject-quicklinks").evaluate(
                        "el => el.dataset.observationEnd = '2026-11-04'")
                subject_fallbacks = [link.get_attribute("href") for link in subject_links.all()]
                subject_metrics = [
                    (link.get_attribute("data-m1-detail"),
                     link.locator(".m1-subject-edition").text_content(),
                     link.locator(".m1-subject-title").text_content(),
                     link.locator(".m1-subject-delta").text_content(),
                     link.locator("small").text_content())
                    for link in subject_links.all()
                ]
                assert all(link.locator(".m1-subject-cta").text_content() == "Download pinned HTML ↗"
                           for link in subject_links.all())
                page.evaluate("""payload => {
                    window.__manifestResultSeen = false;
                    window.__assetResultSeen = false;
                    window.__indexResultSeen = false;
                    window.__abortObserved = null;
                    window.fetch = async (url, opts) => {
                        if (opts.cache !== 'no-store' || !(opts.signal instanceof AbortSignal))
                            throw new Error('Abortable uncached Pages verification required');
                        if (opts.redirect !== 'error')
                            throw new Error('Redirects must not be followed during Pages verification');
                        const stalled = kind => new Promise((_, reject) => {
                            opts.signal.addEventListener('abort', () => {
                                window.__abortObserved = kind;
                                reject(new DOMException('simulated abort', 'AbortError'));
                            }, {once: true});
                        });
                        if (url === 'm1/release-manifest.json') {
                            window.__manifestResultSeen = true;
                            if (payload.caseName === 'stalled-manifest') return stalled('manifest');
                            if (payload.caseName === 'manifest-redirect') throw new TypeError('simulated redirect rejection');
                            if (payload.caseName === 'missing-manifest-stream')
                                return {ok: true, body: null};
                            let body = payload.malformed ? '{' : JSON.stringify(payload.manifest);
                            if (payload.caseName === 'matching-manifest-limit') body = body.padEnd(16384, ' ');
                            if (payload.caseName === 'oversized-manifest') body = body.padEnd(16385, ' ');
                            return new Response(body, {status: payload.status,
                                headers: {'content-type': 'application/json'}});
                        }
                        if (url === 'm1/index.html') {
                            // A valid sibling file must not authorize a different directory URL.
                            window.__indexResultSeen = true;
                            return new Response(payload.asset, {status: 200,
                                headers: {'content-type': 'text/html'}});
                        }
                        if (url === 'm1/') {
                            window.__assetResultSeen = true;
                            if (payload.caseName === 'directory-redirect') throw new TypeError('simulated redirect rejection');
                            if (payload.caseName === 'directory-route-mismatch') return new Response(
                                '<html>different directory bytes</html>', {status: 200,
                                headers: {'content-type': 'text/html'}});
                            if (payload.caseName === 'stalled-html') {
                                const partial = new TextEncoder().encode(payload.asset.slice(0, 24));
                                const stream = new ReadableStream({start(controller) {
                                    controller.enqueue(partial);
                                    opts.signal.addEventListener('abort', () => {
                                        window.__abortObserved = 'html';
                                        controller.error(new DOMException('simulated abort', 'AbortError'));
                                    }, {once: true});
                                }});
                                return new Response(stream, {status: 200,
                                    headers: {'content-type': 'text/html'}});
                            }
                            if (payload.caseName === 'late-html') {
                                opts.signal.addEventListener('abort', () => {
                                    window.__abortObserved = 'late-html';
                                }, {once: true});
                                return new Promise(resolve => setTimeout(() => resolve(
                                    new Response(payload.asset, {status: 200,
                                        headers: {'content-type': 'text/html'}})), 300));
                            }
                            const body = payload.large ? 'x'.repeat(1048577) : payload.asset;
                            return new Response(body, {
                                status: payload.htmlStatus,
                                headers: {'content-type': payload.mime}
                            });
                        }
                        throw new Error('Unexpected simulated asset URL: ' + url);
                    };
                }""", {"manifest": manifest, "status": status, "malformed": malformed,
                         "caseName": name, "htmlStatus": html_status, "asset": html_text,
                         "mime": mime, "large": large})
                page.add_script_tag(content=hosted)
                page.wait_for_function("window.__manifestResultSeen === true", timeout=6000)
                if name in ("matching-manifest-and-html", "matching-manifest-limit") or foreign_subjects:
                    page.wait_for_function(
                        "document.getElementById('latest-atlas').getAttribute('href') === 'm1/'",
                        timeout=6000)
                    assert "Explore latest M1 atlas" in primary.inner_text()
                    assert all(link.get_attribute("href") == "m1/#" + link.get_attribute("data-m1-detail")
                               for link in evidence_links.all())
                    assert all("Inspect 35 exact days" in link.inner_text()
                               for link in evidence_links.all())
                    if foreign_subjects:
                        assert [link.get_attribute("href") for link in subject_links.all()] == subject_fallbacks, name
                        assert all(link.locator(".m1-subject-cta").text_content() == "Download pinned HTML ↗"
                                   for link in subject_links.all()), name
                    else:
                        assert all(link.get_attribute("href") == "m1/#" + link.get_attribute("data-m1-detail")
                                   for link in subject_links.all())
                        assert all(link.locator(".m1-subject-cta").text_content() == "Inspect 35 exact days ↗"
                                   for link in subject_links.all())
                else:
                    # Drain the asynchronous manifest and bounded HTML stream.
                    # A mismatch, 404, oversized response or wrong MIME must
                    # preserve every pinned fallback, not just the hero action.
                    if name in ("changed-html", "missing-html", "incorrect-mime", "oversized-html",
                                "directory-route-mismatch", "directory-redirect", "stalled-html", "late-html"):
                        page.wait_for_function("window.__assetResultSeen === true", timeout=6000)
                    if name in ("stalled-manifest", "stalled-html", "late-html"):
                        expected = {"stalled-manifest": "manifest", "stalled-html": "html",
                                    "late-html": "late-html"}[name]
                        page.wait_for_function("value => window.__abortObserved === value",
                                               arg=expected, timeout=4000)
                        if name == "late-html":
                            page.wait_for_timeout(350)  # aborted fetch ignored signal
                    page.wait_for_timeout(200)
                    if name in ("oversized-manifest", "missing-manifest-stream", "invalid-json"):
                        assert not page.evaluate("window.__assetResultSeen"), name
                    assert primary.get_attribute("href") == pinned, name
                    assert "Download latest M1 atlas HTML" in primary.inner_text(), name
                    assert all(link.get_attribute("href") == pinned for link in links.all()), name
                    assert all(link.locator(".m1-subject-cta").text_content() == "Download pinned HTML ↗"
                               for link in subject_links.all()), name
                assert not page.evaluate("window.__indexResultSeen"), name
                assert [
                    (link.get_attribute("data-m1-detail"),
                     link.locator(".m1-subject-edition").text_content(),
                     link.locator(".m1-subject-title").text_content(),
                     link.locator(".m1-subject-delta").text_content(),
                     link.locator("small").text_content())
                    for link in subject_links.all()
                ] == subject_metrics, name
                assert not errors, (name, errors)
            finally:
                page.close()
        nojs = browser.new_context(java_script_enabled=False)
        try:
            page = nojs.new_page()
            page.set_content(html, wait_until="domcontentloaded")
            assert page.locator("#latest-atlas").get_attribute("href").startswith(
                "https://raw.githubusercontent.com/drevendev/Dayflare/")
            evidence_links = page.locator("#m1-home-evidence a[data-m1-detail]")
            subject_links = page.locator("#m1-subject-quicklinks a.m1-subject-item[data-m1-detail]")
            links = page.locator("a[data-m1-detail]")
            assert evidence_links.count() == 2
            assert subject_links.count() == 10
            assert links.count() == 12
            pinned = page.locator("#latest-atlas").get_attribute("href")
            assert all(link.get_attribute("href") == pinned for link in links.all())
            assert all(link.locator(".m1-subject-cta").text_content() == "Download pinned HTML ↗"
                       for link in subject_links.all())
            page.close()
        finally:
            nojs.close()
    finally:
        context.close()
    print("PASS controlled-DOM Pages simulation: real SHA-256 of synthetic HTML upgrades; "
          "changed/missing/oversized/non-HTML/mismatched/no-JS retain pinned archive (NOT LIVE)",
          flush=True)



def screenshot_evidence(folder):
    images = {p.name: p for p in folder.glob("*.png")}
    if images.keys() != IMAGES:
        raise AssertionError(f"Bad screenshot inventory: missing={IMAGES-images.keys()}")
    receipts, total = {}, 0
    for name, path in sorted(images.items()):
        data = path.read_bytes()
        if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) > 8_000_000:
            raise AssertionError(f"Invalid PNG: {name}")
        offset, width, data_seen = 8, None, False
        while offset < len(data):
            if len(data)-offset < 12:
                raise AssertionError(f"Truncated PNG: {name}")
            length = int.from_bytes(data[offset:offset+4], "big")
            end = offset+12+length
            if end > len(data):
                raise AssertionError(f"Truncated PNG chunk: {name}")
            kind, payload = data[offset+4:offset+8], data[offset+8:end-4]
            if zlib.crc32(kind+payload) & 0xffffffff != int.from_bytes(data[end-4:end], "big"):
                raise AssertionError(f"Corrupted PNG: {name}")
            if offset == 8 and (kind != b"IHDR" or length != 13):
                raise AssertionError(f"Missing PNG IHDR: {name}")
            if kind == b"IHDR":
                if width is not None:
                    raise AssertionError(f"Duplicate IHDR: {name}")
                width = int.from_bytes(payload[:4], "big")
            if kind == b"IDAT":
                data_seen = True
            if kind == b"IEND":
                if length or end != len(data) or not data_seen:
                    raise AssertionError(f"Incomplete PNG: {name}")
                break
            offset = end
        else:
            raise AssertionError(f"Missing PNG end: {name}")
        if width != int(name.split("-")[0]):
            raise AssertionError(f"Wrong viewport screenshot: {name}")
        total += len(data)
        receipts[name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                          "width": width}
    if total > 32_000_000:
        raise AssertionError("Screenshot collection exceeds 32MB")
    return receipts


def main():
    from playwright.sync_api import sync_playwright
    from browser_runner import launch_chromium
    from tools.build_static_release import bundle_files

    members = bundle_files(ROOT)
    manifest = json.loads(members["release-manifest.json"])
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                   text=True, timeout=5).strip()
    folder = ROOT / "artifacts" / "m0-http"
    folder.mkdir(parents=True, exist_ok=True)
    pictures = Path(tempfile.mkdtemp(prefix="run-", dir=folder))
    receipt = {"status": "INCOMPLETE", "head": head, "dataset": manifest["dataset_id"],
               "method": manifest["method_version"], "type": "LOCAL_HTTP_NOT_PAGES",
               "manifest_sha256": hashlib.sha256(members["release-manifest.json"]).hexdigest()}
    try:
        with tempfile.TemporaryDirectory(prefix="dayflare-http-") as tmp:
            root = Path(tmp)
            stage(members, root / "Dayflare")
            synthetic = one_request_fixture()
            dec25 = one_request_dec25_fixture()
            stage({"synthetic-one-request.html": synthetic,
                   "dec25-one-request.html": dec25}, root / "Dayflare")
            with server(root) as address:
                with urlopen(address + "synthetic-one-request.html", timeout=5) as response:
                    assert response.status == 200 and response.read() == synthetic
                for name in ("index.html", "app.js", "styles.css", ARCHIVE,
                             "evidence.html", "release-manifest.json",
                             "m1-cross-subject-20261025.html",
                             "m1-cross-subject-20261025.json",
                             "m1-curated-20261023.html",
                             "m1-curated-20261023.json"):
                    with urlopen(address + name, timeout=5) as response:
                        assert response.status == 200 and response.read() == members[name], name
                with sync_playwright() as playwright:
                    browser = launch_chromium(playwright)
                    try:
                        hosted_m1_entry_guard(browser, members, address)
                        for width in WIDTHS:
                            visitor(browser, address, width, pictures)
                            one_request_view(browser, address, width, pictures)
                            one_request_dec25_view(browser, address, width, pictures, dec25)
                        for width in (390, 1280):
                            identity_view(browser, address, width, pictures)
                            cross_subject_view(browser, address, width, pictures)
                            curated_20_view(browser, address, width, pictures)
                            identity_explorer(browser, address, width, pictures)
                        extra_states(browser, address, root, pictures)
                    finally:
                        browser.close()
        receipt["screenshots"] = screenshot_evidence(pictures)
        receipt["status"] = "PASS"
        print("PASS local HTTP browser, not public Pages; inspect screenshots before acceptance")
    except Exception as exc:
        receipt["status"] = "FAIL"
        receipt["error"] = (type(exc).__name__ + ": " + str(exc))[:500]
        raise
    finally:
        (pictures / "receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True)+"\n")


if __name__ == "__main__":
    main()
