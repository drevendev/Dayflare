"""Full immutable reader replay and native HTTP diagnostic acceptance; no deployment."""
import argparse
import csv
from io import StringIO
import os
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


# Independent arithmetic on Git-retained Dec 1 HTML blob 9dce658072d64e01151366fef77abf64912be9d3.
# Original followed by Wednesday through Tuesday, all deltas doubled exactly.
SIGNAL_ORACLE = {
    "en-4444": [(-753,36),(-601,258),(-624,198),(-604,76),(-548,36),(-655,-250),(-889,-88),(-597,-14)],
    "en-7021": [(704,712),(659,666),(662,674),(712,712),(700,700),(649,658),(274,268),(568,594)],
    "en-316480": [(23,-20),(16,-22),(56,26),(10,-54),(47,30),(-2,-38),(13,-22),(-15,-40)],
    "en-506291": [(-128,88),(-99,100),(-60,74),(-61,128),(-121,64),(-76,102),(-159,74),(-192,-14)],
    "en-758512": [(-157,-166),(-88,-94),(-110,-112),(-124,-112),(-152,-170),(-92,-148),(-168,-202),(-142,-158)],
    "ru-125662": [(-120,-136),(-100,-78),(-87,-104),(-114,-118),(-105,-126),(-63,-66),(-103,-130),(-148,-194)],
    "ru-267579": [(-43,-32),(-44,-42),(-29,-28),(-30,-28),(-48,-32),(-37,-24),(-40,-24),(-28,-14)],
    "ru-1809884": [(-15,-18),(-1,4),(-9,-16),(-38,-46),(-16,-32),(7,12),(-17,-8),(-9,-22)],
    "ru-2019476": [(-18,-8),(-8,4),(-16,2),(-9,-10),(-13,-2),(-14,-4),(-27,-22),(-21,-16)],
    "ru-2214990": [(35,22),(32,22),(28,18),(27,18),(35,32),(14,6),(42,18),(28,18)],
}
# Latest seven-day count and twice the prior-four-week median.
SIGNAL_VOLUMES = {
    "en-4444": (2997, 6747),
    "en-7021": (917, 1130),
    "en-316480": (474, 925),
    "en-506291": (778, 1684),
    "en-758512": (726, 1609),
    "ru-125662": (760, 1640),
    "ru-267579": (52, 147),
    "ru-1809884": (112, 239),
    "ru-2019476": (48, 114),
    "ru-2214990": (73, 111),
}
# Independent doubled-integer arithmetic on published Dec 3 Git blob
# 936ba2f16cde0a6a24e2be33531d54e7c886a6cd; original then Friday–Thursday.
DEC03_ORACLE = {
    "en-23579": [(-272,414),(-54,524),(-311,326),(-286,258),(-169,354),(-207,422),(-300,312),(-172,288)],
    "en-333987": [(1322,1774),(1370,1568),(1354,1314),(995,1224),(930,1422),(1094,1764),(1066,1742),(1199,1610)],
    "en-48193": [(493,700),(305,470),(350,494),(481,768),(605,802),(508,638),(347,458),(250,570)],
    "en-6644": [(4953,4844),(1573,1308),(4121,4100),(4725,4620),(4972,4984),(4812,4710),(4915,4844),(4632,4498)],
    "en-7239234": [(-313,46),(-291,48),(-268,8),(-303,92),(-265,66),(-255,84),(-244,-24),(-295,2)],
    "ru-1016844": [(-7,-72),(-18,-68),(-26,-62),(-3,-30),(-19,-66),(18,-54),(-14,-104),(6,-48)],
    "ru-149670": [(223,104),(194,64),(221,110),(198,74),(157,88),(209,126),(195,90),(158,72)],
    "ru-36225": [(1457,1476),(1307,1158),(1401,1328),(1014,968),(1283,1196),(1428,1560),(962,1086),(1347,1560)],
    "ru-7817": [(65,216),(123,242),(82,200),(105,248),(-59,44),(16,162),(19,208),(82,192)],
    "ru-83471": [(273,364),(198,260),(247,320),(223,292),(200,286),(250,306),(260,354),(280,366)],
}
DEC03_VOLUMES = {
    "en-23579": (3291,6854),
    "en-333987": (9221,17120),
    "en-48193": (3914,7335),
    "en-6644": (5915,6877),
    "en-7239234": (2280,4873),
    "ru-1016844": (244,495),
    "ru-149670": (645,1067),
    "ru-36225": (6055,10653),
    "ru-7817": (891,1717),
    "ru-83471": (593,913),
}
# Independent doubled-integer replay of all 350 dates from the exact #444
# accepted visitor HTML (SHA-256 940555867a024d0fdbf80fc462c4e378f09bbef36e18b39a6bb9d3d072c5ad0b).
# Original followed by Monday–Sunday; a zero is a measured direction, not missing.
DEC06_ORACLE = {
    "en-15132961": [(141,304),(133,282),(70,220),(129,242),(135,262),(103,258),(160,264),(116,296)],
    "en-16824": [(12,190),(77,240),(190,392),(-12,136),(96,238),(-394,-256),(42,146),(53,244)],
    "en-506305": [(35,60),(28,68),(49,48),(8,42),(24,32),(56,72),(41,58),(7,40)],
    "en-703971": [(-62,22),(-58,10),(-44,18),(-54,22),(-58,24),(-50,2),(-61,36),(-45,20)],
    "en-949096": [(-40,-54),(-26,-36),(-24,-56),(-40,-52),(-45,-62),(-44,-44),(-28,-30),(-35,-44)],
    "ru-126535": [(-32,-24),(-26,-18),(-33,-32),(-35,-18),(-25,-20),(-29,-18),(-34,-22),(-17,-16)],
    "ru-1360495": [(-7,50),(7,46),(1,48),(-33,24),(-3,40),(-16,38),(7,58),(-5,46)],
    "ru-1979770": [(2,6),(8,10),(0,4),(6,8),(-1,2),(-2,0),(4,8),(3,4)],
    "ru-3733588": [(11,2),(13,4),(13,6),(12,2),(18,14),(4,0),(21,12),(-15,-26)],
    "ru-71037": [(94,136),(81,102),(120,156),(96,134),(94,108),(92,130),(67,94),(43,92)],
}
DEC06_VOLUMES = {
    "en-15132961": (629,1117), "en-16824": (1453,2894),
    "en-506305": (305,575), "en-703971": (213,488), "en-949096": (227,494),
    "ru-126535": (38,108), "ru-1360495": (67,141), "ru-1979770": (16,30),
    "ru-3733588": (71,131), "ru-71037": (300,506),
}
DEC06_REPORT_PINS = {
    "weekday.html": "8cac9e17c9dfb86f2831f2b12c0e723397b000ec960a30f805266be71de0cb87",
    "weekday.csv": "4c0cb061ef43c005f8e6282cd57e6b42696bbb57893633f0abc6e0c373560349",
}
LEGACY_HTML_PIN = "f9a7f4edbd37998298fad28900d031e216eb701c166b0973163ecd7c5426222e"
# Independent doubled-integer replay of Git-retained Nov 23 summary blob
# b5f88431d31c99f30c5106d1118abc21cd76dee2; original then Tuesday–Monday.
NICHE19_ORACLE = {
    "en-10011": [(-1894,-1536),(-1728,-1548),(-1595,-1122),(-1644,-1482),(-1746,-1438),(-1639,-1298),(-1432,-1062),(-1597,-1266)],
    "en-17880813": [(-27,0),(-29,-4),(-13,4),(-16,4),(-20,0),(-16,0),(-24,-2),(-31,-2)],
    "en-21489": [(-116,-484),(-125,-568),(-127,-552),(-118,-530),(-127,-290),(-20,-120),(-110,-356),(-69,-488)],
    "en-262723": [(-289,-314),(-332,-346),(-206,-244),(-180,-204),(-225,-262),(-251,-238),(-259,-266),(-250,-324)],
    "en-34526": [(-71,122),(-60,78),(-199,42),(-80,16),(-30,282),(-37,60),(-13,126),(-3,128)],
    "en-488005": [(-115,-30),(-98,-6),(-140,-86),(-125,-6),(22,-32),(-67,14),(-102,-24),(-88,-40)],
    "en-52642": [(-712,-22),(-457,170),(-638,70),(-599,60),(-677,-40),(-657,-90),(-648,-128),(-493,-174)],
    "en-63136": [(-385,-590),(-394,-522),(-432,-478),(-233,-462),(-306,-580),(-355,-592),(-289,-552),(-250,-354)],
    "en-703297": [(-197,-108),(-203,-134),(-202,-80),(-162,-104),(-168,-84),(-192,-122),(-161,-50),(-144,-74)],
    "en-72839": [(4703,-3570),(2489,-5798),(3720,-4674),(3358,-4970),(4294,-4452),(5393,-4384),(4493,-3850),(6603,6708)],
    "ru-128613": [(5,68),(-13,16),(28,36),(-63,-10),(-32,24),(-49,32),(32,86),(94,224)],
    "ru-143474": [(-33,-30),(-6,2),(-43,-42),(-31,-38),(-44,-36),(-25,-24),(-9,-8),(-26,-34)],
    "ru-1822889": [(-42,-26),(-37,-20),(-6,4),(-51,-46),(-32,-26),(-24,2),(-54,-42),(-49,-28)],
    "ru-1919610": [(104,146),(67,98),(70,92),(66,110),(104,124),(97,126),(102,140),(114,186)],
    "ru-24522": [(-1,32),(-7,14),(-1,20),(15,30),(-5,32),(-32,2),(-2,26),(34,68)],
    "ru-280643": [(-21,-14),(-21,-6),(-16,-8),(-18,-12),(-17,-14),(-16,-14),(-13,-4),(-25,-26)],
    "ru-5601656": [(4,12),(-13,-2),(4,12),(1,4),(1,8),(8,14),(12,20),(11,16)],
    "ru-72002": [(-34,-12),(-12,16),(-27,-12),(-18,-6),(-43,-18),(-29,-4),(-35,-16),(-49,-32)],
    "ru-787715": [(-53,48),(-66,34),(-55,14),(-67,-14),(-52,42),(-32,46),(-14,80),(2,86)],
}
NICHE19_VOLUMES = {
    "en-10011": (4370, 10634),
    "en-17880813": (37, 101),
    "en-21489": (1344, 2804),
    "en-262723": (2378, 5045),
    "en-34526": (2216, 4503),
    "en-488005": (808, 1731),
    "en-52642": (1974, 4660),
    "en-63136": (3778, 7941),
    "en-703297": (739, 1675),
    "en-72839": (6031, 7359),
    "ru-128613": (768, 1531),
    "ru-143474": (188, 409),
    "ru-1822889": (131, 304),
    "ru-1919610": (341, 578),
    "ru-24522": (198, 397),
    "ru-280643": (82, 185),
    "ru-5601656": (36, 68),
    "ru-72002": (84, 202),
    "ru-787715": (296, 645),
}
PANELS = {
    "nov28": (PIN, ROUTE, OUT, WEEKDAYS, ORACLE, ("2026-10-25", "2026-11-28"), (3, 2), {}),
    "dec1-signal": (
        "6d93986a15cfed35e3f4e22d0a2903a869e2b4f3d06734d6c884bac16c873ce1",
        "https://drevendev.github.io/Dayflare/dayflare-10-2026-12-01-signal.html",
        ROOT / "artifacts/m1-dec1-weekday-reader-browser",
        ("Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "Monday", "Tuesday"),
        SIGNAL_ORACLE, ("2026-10-28", "2026-12-01"), (2, 5), SIGNAL_VOLUMES,
    ),
    "dec03": (
        "9fd5941e1f2d87fb45be55ecfb0a66038e1db3ba721a721a7c6047747392285c",
        "https://drevendev.github.io/Dayflare/dayflare-10-2026-12-03.html",
        ROOT / "artifacts/m1-dec03-weekday-reader-browser",
        ("Friday", "Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"),
        DEC03_ORACLE, ("2026-10-30", "2026-12-03"), (2, 1), DEC03_VOLUMES,
    ),
    "dec06-low-volume": (
        "940555867a024d0fdbf80fc462c4e378f09bbef36e18b39a6bb9d3d072c5ad0b",
        "https://github.com/drevendev/Dayflare/actions/runs/48374156717/artifacts/16319675472",
        ROOT / "artifacts/m1-dec06-weekday-reader-browser",
        ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
        DEC06_ORACLE, ("2026-11-02", "2026-12-06"), (4, 3), DEC06_VOLUMES,
    ),
    "nov23-niche": (
        "8045f27d478ee096adac09db35d35f767b45699aaf009483a206d4d617ef1d64",
        "https://drevendev.github.io/Dayflare/dayflare-19-2026-11-23-summary.html",
        ROOT / "artifacts/m1-nov23-weekday-reader-browser",
        ("Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "Monday"),
        NICHE19_ORACLE, ("2026-10-20", "2026-11-23"), (5, 10), NICHE19_VOLUMES,
    ),
}


def cli(source, panel, *args):
    # Exercise the unchanged implicit default as well as the new explicit panel.
    options = () if panel == "nov28" else ("--panel", panel)
    return [sys.executable, "-m", "tools.m1_weekday_sensitivity", str(source), *options, *args]


def twice(value):
    return 2 * Fraction(value)


def sign(value):
    return (value > 0) - (value < 0)


def verify_json(report, panel="nov28"):
    pin, route, _, weekdays, oracle, dates, counts, volumes = PANELS[panel]
    assert report["source_html_sha256"] == pin
    assert report["source"] == route
    assert report["version"] == "matched-weekday-omission-v1"
    assert (report["observation_start"], report["observation_end"]) == dates
    rows = report["rows"]
    assert len(rows) == len(oracle)
    assert {row["id"] for row in rows} == {
        "detail-" + key.replace("-", "-wikipedia-") for key in oracle
    }
    for row in rows:
        key = row["id"].removeprefix("detail-").replace("-wikipedia-", "-")
        expected = oracle[key]
        if volumes:
            assert (row["latest_views"], twice(row["prior_median_exact"])) == volumes[key]
        else:
            assert "latest_views" not in row and "prior_median_exact" not in row
        assert [x["weekday"] for x in row["omissions"]] == list(weekdays)
        assert [(twice(x["median"]), twice(x["adjacent"])) for x in row["omissions"]] == expected[1:], key
        for i, metric in enumerate(("median", "adjacent")):
            original = expected[0][i]
            values = [pair[i] for pair in expected[1:]]
            field = row[metric]
            assert (twice(field["original"]), twice(field["min"]), twice(field["max"])) == (
                original, min(values), max(values)), (key, metric)
            assert field["direction_sensitive"] is any(sign(x) != sign(original) for x in values)
    assert sum(row["median"]["direction_sensitive"] for row in rows) == counts[0]
    assert sum(row["adjacent"]["direction_sensitive"] for row in rows) == counts[1]
    return sorted(rows, key=lambda row: not (row["median"]["direction_sensitive"] or row["adjacent"]["direction_sensitive"]))


def verify_csv(payload, report, panel):
    """Check all CSV fields against the existing independent integer oracle."""
    pin, route, _, weekdays, oracle, dates, _, _ = PANELS[panel]
    reader = csv.DictReader(StringIO(payload.decode("utf-8"), newline=""))
    assert reader.fieldnames == [
        "method", "source", "source_html_sha256", "observation_start",
        "observation_end", "title_history_id", "edition", "title",
        "omitted_utc_weekday", "days_per_week", "median_delta_numerator",
        "median_delta_denominator", "prior_week_delta_requests",
        "median_direction_changed", "prior_week_direction_changed",
    ]
    rows = list(reader)
    assert len(rows) == 8 * len(oracle)
    assert len({(row["title_history_id"], row["omitted_utc_weekday"]) for row in rows}) == 8 * len(oracle)
    assert any(any("\u0400" <= ch <= "\u04ff" for ch in row["title"]) for row in rows)
    for i, history in enumerate(sorted(report["rows"], key=lambda row: row["id"])):
        key = history["id"].removeprefix("detail-").replace("-wikipedia-", "-")
        expected = oracle[key]
        for j, omitted in enumerate(("none", *weekdays)):
            median2, adjacent2 = expected[j]
            median = Fraction(median2, 2)
            assert adjacent2 % 2 == 0
            assert rows[8*i+j] == {
                "method": "matched-weekday-omission-v1",
                "source": route, "source_html_sha256": pin,
                "observation_start": dates[0], "observation_end": dates[1],
                "title_history_id": history["id"], "edition": key.split("-")[0],
                "title": history["title"], "omitted_utc_weekday": omitted,
                "days_per_week": "7" if j == 0 else "6",
                "median_delta_numerator": str(median.numerator),
                "median_delta_denominator": str(median.denominator),
                "prior_week_delta_requests": str(adjacent2 // 2),
                "median_direction_changed": str(int(sign(median2) != sign(expected[0][0]))),
                "prior_week_direction_changed": str(int(sign(adjacent2) != sign(expected[0][1]))),
            }, (panel, key, omitted)


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--panel", choices=tuple(PANELS), default="nov28")
    args = parser.parse_args()
    panel = args.panel
    pin, history_route, out, weekdays, oracle, dates, counts, volumes = PANELS[panel]
    count = len(oracle)
    source = args.source.resolve()
    assert sha256(source.read_bytes()).hexdigest() == pin
    out.mkdir(parents=True, exist_ok=True)
    outputs = {}
    for filename, args in (("weekday.json", ()), ("weekday.html", ("--html",))):
        command = cli(source, panel, *args)
        payload = subprocess.check_output(command, cwd=ROOT, timeout=20)
        assert payload == subprocess.check_output(command, cwd=ROOT, timeout=20)
        if filename == "weekday.html":
            for encoding in ("cp1252:strict", "ascii:strict"):
                assert payload == subprocess.check_output(
                    command, cwd=ROOT, timeout=20,
                    env=dict(os.environ, PYTHONIOENCODING=encoding))
        (out / filename).write_bytes(payload)
        outputs[filename] = sha256(payload).hexdigest()
    if panel == "nov28":
        assert outputs["weekday.html"] == LEGACY_HTML_PIN, outputs
    report = json.loads((out / "weekday.json").read_bytes())
    rows = verify_json(report, panel)
    csv_command = cli(source, panel, "--csv")
    csv_payload = subprocess.check_output(csv_command, cwd=ROOT, timeout=20)
    assert csv_payload == subprocess.check_output(csv_command, cwd=ROOT, timeout=20)
    legacy_env = dict(os.environ, PYTHONIOENCODING="cp1252:strict")
    assert csv_payload == subprocess.check_output(
        csv_command, cwd=ROOT, timeout=20, env=legacy_env)
    verify_csv(csv_payload, report, panel)
    (out / "weekday.csv").write_bytes(csv_payload)
    outputs["weekday.csv"] = sha256(csv_payload).hexdigest()
    if panel == "dec06-low-volume":
        assert all(outputs[name] == pin for name, pin in DEC06_REPORT_PINS.items()), outputs
    with TemporaryDirectory() as scratch:
        changed = Path(scratch) / "tampered.html"
        changed.write_bytes(source.read_bytes() + b"\n")
        for options in ((), ("--csv",)):
            rejection = subprocess.run(cli(changed, panel, *options), cwd=ROOT, capture_output=True, timeout=20)
            assert rejection.returncode == 2 and not rejection.stdout
            assert b"SHA-256 mismatch" in rejection.stderr
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(out)))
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
                assert f"{counts[0]}/{count} median directions; {counts[1]}/{count} adjacent-week directions change." in page.locator("main").inner_text()
                if panel == "dec1-signal":
                    assert "28 October–1 December 2026 UTC" in page.locator("main").inner_text()
                elif panel == "dec03":
                    assert "30 October–3 December 2026 UTC" in page.locator("main").inner_text()
                elif panel == "dec06-low-volume":
                    assert "2 November–6 December 2026 UTC" in page.locator("main").inner_text()
                    assert "This edition is not asserted to be published." in page.locator("main").inner_text()
                    assert "GitHub sign-in may be required" in page.locator("main").inner_text()
                    archive = page.get_by_role("link", name="Retained source archive", exact=True)
                    assert archive.count() == 1 and archive.get_attribute("href") == history_route
                    assert page.locator('a[href*="#detail-"]').count() == 0
                elif panel == "nov23-niche":
                    assert "20 October–23 November 2026 UTC" in page.locator("main").inner_text()
                else:
                    assert "25 October–28 November 2026 UTC" in page.locator("main").inner_text()
                cards = page.locator("main > section")
                assert cards.count() == count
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
                    if panel == "dec06-low-volume":
                        assert card.locator("a").count() == 0
                    else:
                        assert card.locator("a").get_attribute("href") == history_route + "#" + row["id"]
                    if volumes:
                        volume, median = volumes[row["id"].removeprefix("detail-").replace("-wikipedia-", "-")]
                        expected_median = str(median // 2) + (".5" if median % 2 else "")
                        assert card.locator("p").first.inner_text() == (
                            f"Latest complete week: {volume:,} requests; prior four-week median: {expected_median} requests."
                        )
                    else:
                        assert card.locator("p").count() == 1
                    assert card.locator("caption").count() == 1
                    assert card.locator("tbody tr").count() == 7
                    for j, entry in enumerate(row["omissions"]):
                        tr = card.locator("tbody tr").nth(j)
                        assert tr.locator("th").inner_text() == weekdays[j]
                        assert [Fraction(v) for v in tr.locator("td").all_inner_texts()] == [
                            Fraction(entry["median"]), Fraction(entry["adjacent"])]
                assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth
                    && [...document.querySelectorAll('section, table, code')].every(e =>
                        e.getBoundingClientRect().left >= 0 &&
                        e.getBoundingClientRect().right <= innerWidth + 1)""")
                def shot(label):
                    path = out / f"{width}-{label}.png"
                    page.screenshot(path=str(path))
                    screenshots[path.name] = sha256(path.read_bytes()).hexdigest()
                shot("overview")
                if panel == "dec06-low-volume":
                    focus_targets = [history_route]
                else:
                    focus_targets = [history_route + "#" + row["id"] for row in rows]
                for i, target in enumerate(focus_targets):
                    page.keyboard.press("Tab")
                    focus = page.locator(":focus")
                    assert focus.get_attribute("href") == target
                    assert focus.evaluate("""e => {
                        const s = getComputedStyle(e);
                        return s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2;
                    }""")
                    if i == 0:
                        shot("first-focus")
                if panel == "dec06-low-volume":
                    zero_card = cards.filter(has=page.get_by_role("heading", name="Dungeon Crawl (игра) · RU", exact=True))
                    assert zero_card.count() == 1
                    zero_card.locator("table").scroll_into_view_if_needed()
                    shot("low-volume-table")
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
    scope = ("exact retained replay input, local HTTP Chromium, no deployment"
             if panel == "dec06-low-volume" else "immutable Git input, local HTTP Chromium, no deployment")
    receipt = {"scope": scope,
               "panel": panel, "observation_start": dates[0], "observation_end": dates[1],
               "source_sha256": pin, "outputs": outputs, "screenshots": screenshots,
               "histories": count, "observations": 35 * count, "omission_pairs": 7 * count,
               "original_pairs": count, "median_sensitive": counts[0], "adjacent_sensitive": counts[1],
               "csv_scenarios": 8 * count, "csv_legacy_stdout_utf8": True,
               "legacy_html_exact": outputs["weekday.html"] == LEGACY_HTML_PIN if panel == "nov28" else None}
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"PASS {panel}: real pinned CLI JSON/HTML/CSV twice, {8 * count} CSV scenarios and UTF-8 under cp1252 stdout, {16 * count} exact doubled deltas, {4 * count} range bounds, tamper rejection, 320/390/1280 no-JS keyboard and tables")


if __name__ == "__main__":
    main()
