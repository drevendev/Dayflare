"""Keep the hosted atlas and separate dated downloads immediately discoverable."""
from pathlib import Path
import re
import hashlib
import unittest

ROOT = Path(__file__).resolve().parents[1]
RAW = "https://raw.githubusercontent.com/drevendev/Dayflare/master/"
HOSTED = "https://drevendev.github.io/Dayflare/"
ONLINE = "## Start here — explore the atlas online"
OFFLINE = "## Offline archives and CSV"
FILES = (
    "downloads/dayflare-30-2026-11-21.html",
    "downloads/dayflare-19-2026-11-23-summary.html",
    "downloads/dayflare-19-2026-11-23-weekly-signals.csv",
    "downloads/dayflare-10-2026-11-24-weekly-signals.csv",
)


class VisitorQuickstartTests(unittest.TestCase):
    def test_hosted_entry_precedes_offline_archives_and_reproduction(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for heading in (ONLINE, OFFLINE):
            self.assertEqual(readme.count(heading), 1)
        self.assertEqual(re.findall(r"^## (.+)$", readme, re.M)[:2],
                         [ONLINE[3:], OFFLINE[3:]])
        section = readme.split(ONLINE, 1)[1].split("\n## ", 1)[0]
        self.assertEqual(re.findall(r"\]\((https?://[^)]+)\)", section),
                         [HOSTED, HOSTED + "m1/archives/906fc915646ad66eff2c05e46ef01ef2ee29e95d40d72a4d90dc7d5e0c23ce81/index.html",
                          "https://github.com/drevendev/Dayflare/pull/521#pullrequestreview-6427373713",
                          HOSTED + "m1/archives/906fc915646ad66eff2c05e46ef01ef2ee29e95d40d72a4d90dc7d5e0c23ce81/index.html#detail-en-wikipedia-5134",
                          HOSTED + "m1/archives/906fc915646ad66eff2c05e46ef01ef2ee29e95d40d72a4d90dc7d5e0c23ce81/index.html#detail-ru-wikipedia-10646",
                          HOSTED + "dayflare-10-2026-12-03.html",
                          HOSTED + "weekday-10-2026-12-03.html",
                          HOSTED + "weekday-10-2026-12-03.csv",
                          HOSTED + "dayflare-10-2026-12-01-signal.html",
                          HOSTED + "weekday-10-2026-12-01-signal.html",
                          HOSTED + "weekday-10-2026-12-01-signal.csv",
                          HOSTED + "one-request-10-2026-12-01.csv",
                          "https://github.com/drevendev/Dayflare/pull/442#issuecomment-7550930355",
                          HOSTED + "dayflare-10-2026-11-29.html",
                          HOSTED + "dayflare-10-2026-11-29.html#detail-en-wikipedia-6644",
                          HOSTED + "dayflare-10-2026-11-28.html",
                          HOSTED + "dayflare-10-2026-11-28.html#detail-en-wikipedia-6644",
                          HOSTED + "dayflare-10-2026-11-26.html",
                          HOSTED + "dayflare-10-2026-11-24.html",
                          HOSTED + "dayflare-19-2026-11-23-v2.html",
                          HOSTED + "dayflare-19-2026-11-23-summary.html",
                          HOSTED + "weekday-19-2026-11-23.html",
                          HOSTED + "weekday-19-2026-11-23.csv",
                          HOSTED + "sensitivity-19-2026-11-23.html",
                          HOSTED + "sensitivity-10-2026-11-24.html",
                          HOSTED + "weekday-10-2026-11-28.html",
                          HOSTED + "weekday-10-2026-11-28.csv",
                          HOSTED + "edition-share-2026-11-29.html"])
        self.assertIn("No installation or download required", section)
        self.assertIn("350 daily request counts across ten selected", section)
        self.assertIn("26 October–29 November 2026 UTC", section)
        self.assertIn("5,745 requests on 23–29 November, versus 3,348", section)
        self.assertIn("25 October–28 November 2026 UTC", section)
        self.assertIn("5,633 requests on 22–28 November, versus 3,316", section)
        self.assertIn("23 October–26 November 2026 UTC", section)
        self.assertIn("21 October–24 November 2026 UTC", section)
        self.assertIn("665 daily request counts across 19 selected", section)
        self.assertIn("20 October–23 November 2026 UTC", section)
        self.assertIn("dated snapshot", section)
        self.assertIn("not a live data feed", section)
        recovery_headings = (
            "**Offline rebuild of the same candidate:**",
            "**Historical browser evidence (expired download):**",
            "**Historical full-ZIP rebuild (only if you already saved the original):**",
            "**Rebuild from Git after the Actions archives expire:**",
        )
        for heading in recovery_headings:
            self.assertEqual(readme.count(heading), 1)
            self.assertLess(readme.index(OFFLINE), readme.index(heading))
        self.assertLess(readme.index(recovery_headings[0]), readme.index(recovery_headings[1]))
        self.assertLess(readme.index(recovery_headings[2]), readme.index(recovery_headings[3]))

    def test_dec14_immutable_reader_first_with_dated_public_evidence(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        section = readme.split(ONLINE, 1)[1].split("\n## ", 1)[0]
        first = next(line for line in section.splitlines() if line.startswith("- **"))
        for expected in (HOSTED + "m1/archives/906fc915646ad66eff2c05e46ef01ef2ee29e95d40d72a4d90dc7d5e0c23ce81/index.html",
                         "700 daily request counts", "20 selected EN/RU title histories",
                         "10 November–14 December 2026 UTC", "retrieved 17 December 13:13:14 UTC",
                         "immutable dated snapshot", "not a live feed or a representative ranking",
                         "pull/521#pullrequestreview-6427373713"):
            self.assertIn(expected, first)
        self.assertEqual(section.count("](" + HOSTED + "m1/archives/906fc915646ad66eff2c05e46ef01ef2ee29e95d40d72a4d90dc7d5e0c23ce81/index.html" + ")"), 1)
        for expected in ("#detail-en-wikipedia-5134", "#detail-ru-wikipedia-10646",
                         "8–14 December 2026 UTC, 41,736 and 6,132 requests",
                         "+8,892 and +1,362 vs their preceding seven days",
                         "+14,495.5 and +2,015 vs their respective prior-four-week medians",
                         "separate title-scoped request histories, not unique readers or verified entity equivalence"):
            self.assertIn(expected, first)

    def test_one_request_export_is_discoverable_with_scope_and_dated_evidence(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        section = readme.split(ONLINE, 1)[1].split("\n## ", 1)[0]
        route = HOSTED + "one-request-10-2026-12-01.csv"
        self.assertEqual(section.count(route), 1)
        line = next(line for line in section.splitlines() if route in line)
        for expected in ("28 October–1 December 2026 UTC", "110 rows",
                         "10 observed, 100 hypothetical", "24 columns",
                         "exact ratio, not a percentage", "undefined at zero baseline",
                         "Not new measurements, a forecast or a confidence interval",
                         "pull/442#issuecomment-7550930355"):
            self.assertIn(expected, line)

    def test_hosted_baseline_diagnostics_keep_distinct_windows_and_evidence(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        diagnostic = readme.split("**Explore baseline sensitivity:**", 1)[1].split("\n## ", 1)[0]
        for expected in ("4 of 19 direction-sensitive, 20 October–23 November UTC",
                         "0 of 10, 21 October–24 November UTC",
                         "not a confidence interval or forecast",
                         "24 November edition, not a later refresh",
                         "70 omission cases across ten histories",
                         "Three histories change direction against the prior-four-week median",
                         "two against the preceding seven-day total"):
            self.assertIn(expected, diagnostic)
        receipt = readme.split("**1 December 2026 — hosted baseline diagnostics.**", 1)[1].split("\n## ", 1)[0]
        for expected in ("6a810635d26098e661c0464fd269e5610b9109f3", "46568444813", "46568446353",
                         "13ce6f45fcbd0848ea1d24a6376bf6cdefec096e19a630e3721c416a33ff6023",
                         "4e5fa29bc8c9a984ed969d071b2148efc08418be4d9ffe5df19bc0c51bafc627",
                         "maintainer-reported anonymous HTTPS check", "not a fresh production browser test"):
            self.assertIn(expected, receipt)
        method = (ROOT / "docs/M1_BASELINE_SENSITIVITY.md").read_text(encoding="utf-8")
        for route in ("sensitivity-19-2026-11-23.html", "sensitivity-10-2026-11-24.html"):
            self.assertIn(HOSTED + route, method)
        self.assertIn("not itself a Pages deployment when generated locally", method)

    def test_nov28_public_receipt_is_dated_and_source_bound(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        section = readme.split("**2 December 2026 — verified public Nov 28 atlas and weekday diagnostic.**", 1)[1].split("\n## ", 1)[0]
        for expected in (
            "ec89e1f3d0482f8ab851f4cf0db617d0137ff63e", "46831849849",
            "46851610069/job/143357485246", "15588557342",
            "ca948ecaf1eac71ab462ce88fc5eba00f95e319ed24a9108f2c45855c719a648",
            "179dca0d55b4cdb58cdbd5d3c1f8a01b74f3763889bbad34a3c6f5da0a8e3c63",
            "f9a7f4edbd37998298fad28900d031e216eb701c166b0973163ecd7c5426222e",
            "09:31:00–09:31:25 UTC", "23 public assets", "320/390/1280 px",
            "350 daily title-scoped request counts", "25 October–28 November 2026 UTC",
            "retrieved 1 December 14:25:53 UTC", "not independently authenticated",
            "not a continuous availability or freshness guarantee",
        ):
            self.assertIn(expected, section)

    def test_nov29_public_receipt_is_dated_and_source_bound(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        section = readme.split("**3 December 2026 — verified public Nov 29 atlas.**", 1)[1].split("\n## ", 1)[0]
        for expected in (
            "09557600bf8d778af764bcd2469388523a254375", "47002450660",
            "47019926579/job/143958764790", "15678557922",
            "9e52fb1f7843baa5b55ff0c05ed8f903f43b8acd1b0d04dd4855e05fd9e51605",
            "825d716ac7711b61c067fc53a9beeeab659fc10d6d0d3e03dd938d4c792a2a9e",
            "02:29:16–02:30:05 UTC", "24 public assets", "320/390/1280 px",
            "350 daily title-scoped request counts", "26 October–29 November 2026 UTC",
            "retrieved 2 December 14:26:41 UTC", "not independently authenticated",
            "not a continuous availability or freshness guarantee",
        ):
            self.assertIn(expected, section)

    def test_dec1_public_visitor_receipt_preserves_distinct_cohorts_and_pins(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        state = (ROOT / "control/STATE_AND_QUEUE.md").read_text(encoding="utf-8")
        path = "docs/PAGES_VISITOR_RECEIPT_2026-12-04.md"
        receipt = (ROOT / path).read_text(encoding="utf-8")
        section = readme.split(ONLINE, 1)[1].split("\n## ", 1)[0]
        self.assertIn("28 October–1 December 2026 UTC", section)
        self.assertIn("three matching histories", section)
        self.assertIn("not lifecycle labels", section)
        self.assertIn("requests per million edition-wide views", section)
        self.assertIn("not a population or unique-reader comparison", section)
        self.assertIn("](" + path + ")", readme)
        self.assertIn("](../" + path + ")", state)
        for expected in (
            "6a65a80d31bde7ba644505a91b904ee1c5b94d0a",
            "47353940622", "47364134281/job/145149227245", "15856283142",
            "0f4c55f507e733394fb329f7427828730070552a", "6191909527",
            "d74506ac115fbdc2f187741955447f4c9218b2d6e83ba7b5d163963310a75b09",
            "6d93986a15cfed35e3f4e22d0a2903a869e2b4f3d06734d6c884bac16c873ce1",
            "f9b2bb77312aab1d409fcf4bc8acbe9e5c93c4b31ad3e283fab696d1fa59dba7",
            "26 public assets", "27 inventory entries", "21 browser journeys",
            "320/390/1280 px", "350 daily", "15 weekly", "70 paired daily",
            "15 specialist screenshots", "HTTP_AND_BROWSER_PASS_REVIEW_PENDING",
            "not a continuous availability or freshness guarantee",
            "not independently authenticated", "47242979446", "6181763869",
            "8f3b61e38232623bf9f45f95f24eee26cca0c8620a72083bd28cbe24f9f3bd9b",
        ):
            self.assertIn(expected, receipt)

    def test_dec1_weekday_report_is_discoverable_and_public_receipt_is_attributed(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        state = (ROOT / "control/STATE_AND_QUEUE.md").read_text(encoding="utf-8")
        path = "docs/PAGES_VISITOR_RECEIPT_2026-12-05.md"
        receipt = (ROOT / path).read_text(encoding="utf-8")
        section = readme.split(ONLINE, 1)[1].split("\n## ", 1)[0]
        self.assertIn("two of ten histories change direction against the prior-four-week median", section)
        self.assertIn("five against the preceding seven-day total", section)
        self.assertIn("Compare six-day totals only with six-day totals", section)
        self.assertIn("not a forecast or confidence interval", section)
        self.assertIn("](" + path + ")", readme)
        self.assertIn("](../" + path + ")", state)
        for expected in (
            "bbcee3be01803838853df94aefde87a8112f8db1",
            "47453260290", "47460699407/job/145485247389", "15906812295",
            "6197922421", "7430179289",
            "5b428f2a2e65092fa688da544ec4bdee4c1411da24e6e2ae3311e66e3681a548",
            "7d15d8626026365aef2460524722f1938a9667deb3b45996e8bd2f0213c2ab43",
            "6d93986a15cfed35e3f4e22d0a2903a869e2b4f3d06734d6c884bac16c873ce1",
            "522812bdf3a01a3e676f6a4860efe39487a83e0418fc100111d0a2e0a6d8d883",
            "27/27 served assets", "24/24 Chromium journeys", "320/390/1280 px",
            "70 omission cases", "nine new screenshots", "117 PNG digests",
            "introduction only", "not independently authenticated",
            "not a continuous availability or freshness guarantee",
        ):
            self.assertIn(expected, receipt)

    def test_dec3_reader_and_public_receipt_source_bound(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        state = (ROOT / "control/STATE_AND_QUEUE.md").read_text(encoding="utf-8")
        path = "docs/PAGES_VISITOR_RECEIPT_2026-12-06.md"
        receipt = (ROOT / path).read_text(encoding="utf-8")
        section = readme.split(ONLINE, 1)[1].split("\n## ", 1)[0]
        first = next(line for line in section.splitlines() if line.startswith("- **") and "dayflare-10-2026-12-03.html" in line)
        for expected in ("dayflare-10-2026-12-03.html", "350 daily request counts",
                         "30 October–3 December 2026 UTC", "two matching histories",
                         "Photoelectric effect", "Dwarf Fortress", "not lifecycle labels"):
            self.assertIn(expected, first)
        self.assertIn("](" + path + ")", readme)
        self.assertIn("](../" + path + ")", state)
        for expected in (
            "754f92338cf12ceb32438a60963ba25beec6682b", "47709386921",
            "47716082708/job/146292527490", "16016110104", "7467782798",
            "69c3cf9ba77e0d99f3736a8f2ea3ff50426c219ae5662f01af3da9024f0070e1",
            "9fd5941e1f2d87fb45be55ecfb0a66038e1db3ba721a721a7c6047747392285c",
            "3a7b3b441e2cc93c0d017383cb8fadd5dede1937a7c81b1c08ba414f83ef0f64",
            "28/28 served assets", "29 inventory entries", "27/27 Chromium journeys",
            "320/390/1280 px", "350 daily", "10 filtered weekly CSV rows",
            "70 pair daily CSV rows", "foreign dataset rejection", "15 new Dec 3",
            "132 unique screenshot hashes", "HTTP_AND_BROWSER_PASS_REVIEW_PENDING",
            "not independently authenticated", "not a continuous availability or freshness guarantee",
        ):
            self.assertIn(expected, receipt)

    def test_dec3_weekday_report_is_discoverable_and_evidence_is_attributed(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        state = (ROOT / "control/STATE_AND_QUEUE.md").read_text(encoding="utf-8")
        path = "docs/PAGES_VISITOR_RECEIPT_2026-12-08.md"
        receipt = (ROOT / path).read_text(encoding="utf-8")
        section = readme.split(ONLINE, 1)[1].split("\n## ", 1)[0]
        first = next(line for line in section.splitlines() if line.startswith("- **") and "dayflare-10-2026-12-03.html" in line)
        for expected in ("weekday-10-2026-12-03.html",
                         "two of ten histories", "preceding-week direction in one",
                         "Compare six-day totals only with six-day totals",
                         "not a forecast or confidence interval"):
            self.assertIn(expected, first)
        self.assertIn("](" + path + ")", readme)
        self.assertIn("](../" + path + ")", state)
        for expected in (
            "3ab86fd2019a6bf8fede9f0d629d5e2a811f9680", "47852751731",
            "47866759222/job/146795046481", "16080856962", "7504744919",
            "f3877417389c488860706b31c1c9fd1749e2e883d9849e9baf6a18d313220f82",
            "601203ebd60d3e40a8a47ff9db47c6a338111d4b6bbf4bf672cb026de37cd9ab",
            "9fd5941e1f2d87fb45be55ecfb0a66038e1db3ba721a721a7c6047747392285c",
            "b3af47b1f5255b8d194078a1f933c060565e9cbb0943346a1654a66c75c73279",
            "29/29 served assets", "30 inventory entries", "320/390/1280 px",
            "70 omission cases", "10 unique history links", "nine new screenshots",
            "141 unique screenshot hashes", "remained pending", "not independently authenticated",
            "not a continuous availability or freshness guarantee",
        ):
            self.assertIn(expected, receipt)

    def test_public_weekday_csv_links_match_dated_receipt(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        state = (ROOT / "control/STATE_AND_QUEUE.md").read_text(encoding="utf-8")
        path = "docs/PAGES_VISITOR_RECEIPT_2026-12-09.md"
        receipt = (ROOT / path).read_text(encoding="utf-8")
        section = readme.split(ONLINE, 1)[1].split("\n## ", 1)[0]
        self.assertIn("ten title histories × eight scenarios", section)
        self.assertIn("Keep the four dated cohorts separate", section)
        self.assertIn("no account or JavaScript required", section)
        self.assertIn("](" + path + ")", section)
        self.assertIn("](../" + path + ")", state)
        for route, window, csv_pin, atlas_pin in (
            ("weekday-10-2026-12-03.csv", "2026-10-30–2026-12-03",
             "a82b6f9e32277ff7a63b2f4b5beece81764edee0d964e8bd3db774e5bd7b9e0e",
             "9fd5941e1f2d87fb45be55ecfb0a66038e1db3ba721a721a7c6047747392285c"),
            ("weekday-10-2026-12-01-signal.csv", "2026-10-28–2026-12-01",
             "abe80654c5816323705df5f0c8e0245f27c5251103233527fb9e442f902e4bf8",
             "6d93986a15cfed35e3f4e22d0a2903a869e2b4f3d06734d6c884bac16c873ce1"),
            ("weekday-10-2026-11-28.csv", "2026-10-25–2026-11-28",
             "66007eae65ba6c0c357ce247172865b3d513830efc6f6e2a241e0e6dfeb59d7f",
             "179dca0d55b4cdb58cdbd5d3c1f8a01b74f3763889bbad34a3c6f5da0a8e3c63"),
        ):
            self.assertEqual(section.count(HOSTED + route + ")"), 1)
            line = next(line for line in section.splitlines() if HOSTED + route + ")" in line)
            self.assertIn(HOSTED + route.replace(".csv", ".html") + ")", line)
            for value in (route, window, csv_pin, atlas_pin):
                self.assertIn(value, receipt)
        for expected in (
            "5dc0716d192f510ea805634a96c10267d0a062a3", "48163370402",
            "48175077830/job/147862834247", "16222744561", "7534411008",
            "d62eca3f3ffdebbb2cf305c2a9378ed221a57db391f81c6e79d86d4797d548a4",
            "d93931280b6539cb535881a192126ba3bcfb94096e680b872897be15f29fa7b8",
            "32/32 served assets", "Nine no-JavaScript keyboard downloads",
            "144 screenshot hashes", "240 scenarios", "not a continuous availability or freshness guarantee",
            "not independently authenticated",
        ):
            self.assertIn(expected, receipt)

    def test_nov23_weekday_receipt_and_four_downloads(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        state = (ROOT / "control/STATE_AND_QUEUE.md").read_text(encoding="utf-8")
        path = "docs/PAGES_VISITOR_RECEIPT_2026-12-11.md"
        receipt = (ROOT / path).read_text(encoding="utf-8")
        section = readme.split(ONLINE, 1)[1].split("\n## ", 1)[0]
        self.assertIn("Keep the four dated cohorts separate", section)
        self.assertIn("152 rows", section)
        line = next(line for line in section.splitlines()
                    if HOSTED + "weekday-19-2026-11-23.csv)" in line)
        for expected in ("weekday-19-2026-11-23.html", "19-title atlas",
                         "five of 19 histories", "ten against the preceding",
                         "Compare six-day totals only with six-day totals"):
            self.assertIn(expected, line)
        self.assertIn("](" + path + ")", section)
        self.assertIn("](../" + path + ")", state)
        for expected in (
            "efb50fdde6e05a69d5d8218e98d4f0148e8a7edf", "48753828283",
            "48763433805/job/149908969048", "16512040426", "6297232817",
            "f622228f0c94731314b105e341962570a9c6f229878d13d07a8ef3a0c45f4666",
            "e42fe4563f750c8eaa11a4ba2105878467beaa8d59120daa110d26d2d0727520",
            "55406d6aeb399adb6d9b240e55ad519662112028d4bc4b0d1eaf63f52eab514d",
            "8045f27d478ee096adac09db35d35f767b45699aaf009483a206d4d617ef1d64",
            "35/35 served assets", "36 inventory entries", "320/390/1280 px",
            "665 daily", "152 scenarios", "133 omission", "126 screenshot",
            "12 screenshots", "not a continuous availability or freshness guarantee",
            "not independently authenticated",
        ):
            self.assertIn(expected, receipt)

    def test_dated_downloads_precede_reproduction_instructions(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertEqual(readme.count(OFFLINE), 1)
        section = readme.split(OFFLINE, 1)[1].split("\n## ", 1)[0]
        self.assertEqual(re.findall(r"\]\((https://raw\.githubusercontent\.com/[^)]+)\)", section),
                         [RAW + path for path in FILES])
        for path in FILES:
            self.assertTrue((ROOT / path).is_file(), path)
        self.assertIn("18 October–21 November 2026 UTC", section)
        self.assertIn("20 October–23 November 2026 UTC", section)
        self.assertIn("21 October–24 November 2026 UTC", section)
        self.assertIn("These links are offline copies", section)
        self.assertIn("separate access route to the same dated bytes", section)
        self.assertIn("do not combine them as one ranking", section)
        self.assertIn("import it as UTF-8", section)

    def test_dec08_historical_candidate_access_is_separate_and_pinned(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        section = readme.split(OFFLINE, 1)[1].split("\n## ", 1)[0]
        candidate = section.split("### Newer 30-title historical candidate", 1)[1]
        for expected in (
            "8 December 2026",
            "not published",
            "30 selected EN/RU title histories",
            "1,050 daily request counts",
            "4 November–8 December 2026 UTC",
            "retrieved 11 December 22:22:29 UTC",
            "actions/runs/49028005731",
            "artifact 16639507968 expired on",
            "no longer lists it as of 27 December",
            "issuecomment-7980730662",
            "Only if you already saved that ZIP",
            "requires GitHub sign-in",
            "26 December 2026 at 21:24 UTC",
            "not a Pages release",
            "fa5141585fcf3ba9a6b2ed005e08caf97cf4d2d81e5c9ed556551fe6d17f78e5",
            "historical/index.html",
            "pull/474#issuecomment-7661085572",
            "48887800173/artifacts/16575152557",
            "10 January 2027 at 22:22 UTC",
            "603a46e873c1780d7f157183d1b2d9d95d70480b",
            "python -m tools.m1_30_replay original-dec08.zip dayflare-30-dec08",
            "--expected-sha256 c2987debc6b81e61b4cbddb37c7d670b9e2e38eaf183e51d5d05e316f80d64e3",
            "--source-feedback --historical-edition",
            "48199f08b370542e3c65c19d2342691a776f78e7dd7921fbebc3ab7117b61fb0 dayflare-30-dec08/index.html | sha256sum --check",
            "No new Wikimedia requests",
            "Neither local rebuild nor Actions download establishes public deployment",
            "20548db1042297b593ece8f35b60f066dfb1008e",
            "python -m tools.m1_30_signal_csv original-dec08.zip weekly-signals-dec08.csv",
            "--original-sha256 c2987debc6b81e61b4cbddb37c7d670b9e2e38eaf183e51d5d05e316f80d64e3",
            "30 data rows (one per title history) and 25 columns",
            "blank at zero",
            "refuses to overwrite a file",
            "13 December independent original-ZIP replay",
            "issuecomment-7676795846",
            "4fd602e37f954799d5f038c6eed0f351ef29f31edd142817f6bf2ba95ff1f00c",
            "docs/M1_BASELINE_SENSITIVITY.md#matched-weekday-sensitivity--8-december-30-title-historical-candidate",
            "240-row CSV",
            "not a public CSV download",
            "docs/M1_30_SOURCE_CAPSULE.md#export-distinct-weekly-signals-for-analysis",
        ):
            self.assertIn(expected, candidate)
        self.assertNotIn(HOSTED, candidate)
        self.assertNotIn("/artifacts/16639507968", candidate)
        self.assertLess(candidate.index("48887800173/artifacts/16575152557"),
                        candidate.index("**Historical browser evidence (expired download):**"))
        self.assertEqual(candidate.count("--original-zip"), 1)
        self.assertEqual(candidate.count("48199f08b370542e3c65c19d2342691a776f78e7dd7921fbebc3ab7117b61fb0"), 2)
        self.assertNotIn("not been independently executed", candidate)
        guide = (ROOT / "docs/M1_BASELINE_SENSITIVITY.md").read_text(encoding="utf-8")
        dec08 = guide.split("## Matched-weekday sensitivity — 8 December 30-title historical candidate", 1)[1].split("\n## ", 1)[0]
        for expected in (
            "b19845ca40b4e3098b21a413e0f4aaf555c34c0c",
            "48199f08b370542e3c65c19d2342691a776f78e7dd7921fbebc3ab7117b61fb0",
            '--panel dec08 --html > dec08-weekday.html',
            '--panel dec08 --csv > dec08-weekday.csv',
            "240 data rows", "210 matched six-day scenarios", "5/30", "7/30",
            "718ca418ec1a2190450d7aa752a6a97b4d264603859b13179c7135069e72176b",
            "NOT_RUN", "not a public Pages release",
        ):
            self.assertIn(expected, dec08)
        self.assertNotIn(HOSTED, dec08)

    def test_fixed_comparison_quickstart_prefers_retained_november_capsule(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        section = readme.split("**Compare November and December attention changes:**", 1)[1]
        section = section.split("**Explore both windows in a browser offline:**", 1)[0]
        anchor = "docs/M1_30_SOURCE_CAPSULE.md#reproduce-matched-weekday-reversals-after-the-november-original-expires"
        fallback = "docs/M1_30_SOURCE_CAPSULE.md#compare-two-overlapping-dated-30-title-source-windows"
        self.assertLess(section.index(anchor), section.index(fallback))
        for expected in ("Git-retained November source capsule", "verified December 8 original ZIP",
                         "No November ZIP download is required", "--earlier-capsule --comparison-only",
                         "540 identical title/date observations", "not independent samples",
                         "24 December 2026 at 15:25 UTC", "not a copy of that ZIP"):
            self.assertIn(expected, section)
        guide = (ROOT / "docs/M1_30_SOURCE_CAPSULE.md").read_text(encoding="utf-8")
        self.assertIn("--earlier-capsule --comparison-only", guide)
        self.assertIn("4f6399a4760aa4a1b621fa3445390f5ed03c61b49e45c9fa4764fc4bc471e1ce", guide)
        self.assertTrue((ROOT / "evidence/m1-30-20261124-source.xz.b64").is_file())

    def test_pinned_cross_window_reader_quickstart(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        candidate = readme.split("### Newer 30-title historical candidate", 1)[1].split("\n## ", 1)[0]
        paragraph = next(line for line in candidate.splitlines()
                         if line.startswith("**Explore both windows in a browser offline:**"))
        for expected in (
            "docs/M1_30_SOURCE_CAPSULE.md#reproduce-matched-weekday-reversals-after-the-november-original-expires",
            "Git-retained November source capsule", "10 January 2027 at 22:22 UTC",
            "separately verified local December capsule", "--comparison-html",
            "open the file locally", "30 histories", "both, one or neither signed direction",
            "No November ZIP download, new Wikimedia requests or public deployment",
            "December capsule is not retained in Git",
        ):
            self.assertIn(expected, paragraph)
        self.assertNotIn(HOSTED, paragraph)
        self.assertLess(candidate.index("**Compare November and December attention changes:**"),
                        candidate.index(paragraph))
        self.assertLess(candidate.index(paragraph), candidate.index("**Test how large the reversals are:**"))
        guide = (ROOT / "docs/M1_30_SOURCE_CAPSULE.md").read_text(encoding="utf-8")
        self.assertIn("### Reproduce matched-weekday reversals after the November original expires", guide)
        self.assertIn("--earlier-capsule --comparison-html", guide)
        self.assertIn("08e18e748487ac8d9d5776a1ed43d0a18fdd4d9e5434488b5f37d7e438eb6d0b", guide)

    def test_dec08_quiet_switch_quickstart_is_local_pinned_and_discoverable(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        candidate = readme.split("### Newer 30-title historical candidate", 1)[1].split("\n## ", 1)[0]
        anchor = "does-the-quietrecovery-decision-survive-a-matched-weekday-omission"
        self.assertIn("docs/M1_BASELINE_SENSITIVITY.md#" + anchor, candidate)
        self.assertIn("2,880-scenario CSV", candidate)
        self.assertIn("No full-week profile matches", candidate)
        self.assertIn("not observed recovery or a public Pages route", candidate)
        self.assertNotIn(HOSTED, candidate)
        guide = (ROOT / "docs/M1_BASELINE_SENSITIVITY.md").read_text(encoding="utf-8")
        heading = "Does the quiet/recovery decision survive a matched weekday omission?"
        self.assertEqual(re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-"), anchor)
        section = re.split(r"^#{1,3} ", guide.split("### " + heading, 1)[1], maxsplit=1, flags=re.M)[0]
        for expected in (
            "f745dcba052b59e1e9b96f9a1af7ec77525ce4b3",
            "48199f08b370542e3c65c19d2342691a776f78e7dd7921fbebc3ab7117b61fb0",
            '--panel dec08 --weekday-explained-csv > dec08-quiet-weekday.csv',
            '--panel dec08 --weekday-html > dec08-quiet-switches.html',
            "c76d90e51d1b832418b64843214a5116dd9c8c2a6301d478a3b952eb5dcf7481",
            "af27f9d2aef38b9456b9493b7ce84ab83d3e02d86b511d428104a866537660f5",
            "not the full integrated CLI", "VISUAL_NOT_VERIFIED",
            "issuecomment-7723247578", "issuecomment-7724515695",
            "+86 requests", "+41 requests",
        ):
            self.assertIn(expected, section)
        self.assertLess(section.index('"$reader" | sha256sum --check'),
                        section.index("--weekday-explained-csv"))
        self.assertNotIn(HOSTED, section)

    def test_dec14_weekday_guide_distinguishes_hosted_source_from_local_report(self):
        guide = (ROOT / "docs/M1_BASELINE_SENSITIVITY.md").read_text(encoding="utf-8")
        heading = "## Weekday sensitivity for the 14 December 20-title atlas"
        self.assertEqual(guide.count(heading), 1)
        section = guide.split(heading, 1)[1].split("\n## ", 1)[0]
        for expected in (
            HOSTED + "m1/archives/906fc915646ad66eff2c05e46ef01ef2ee29e95d40d72a4d90dc7d5e0c23ce81/index.html",
            "297688ba0c1efc01b08eb1e42ed139a1ca38604eee1671e87a1fb1a11d682b35",
            "--panel dec14 --html > dec14-weekday.html",
            "--panel dec14 --csv > dec14-weekday.csv",
            "160 data rows", "140 matched six-day scenarios", "700 daily counts",
            "The diagnostic itself is local output, not a hosted report",
        ):
            self.assertIn(expected, section)
        self.assertLess(section.index("sha256sum --check"), section.index("--panel dec14 --html"))
        self.assertEqual(section.count(HOSTED), 1)

    def test_updated_reader_preserves_historical_download_and_exact_bytes(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        historical = "downloads/dayflare-19-2026-11-23.html"
        self.assertIn(RAW + historical + ")", readme)
        opposite = "downloads/dayflare-19-2026-11-23-opposite.html"
        self.assertIn(RAW + opposite + ")", readme)
        pins = {
            historical: "b7b44b1757933a9b2d788fcddd63980cb64cfcd31f1996c8eb08eded0daf6d64",
            opposite: "aa7dff711511f4ee9239ca0bdc249a03adfa85f571c050ba57937edcc8c026c6",
            FILES[1]: "8045f27d478ee096adac09db35d35f767b45699aaf009483a206d4d617ef1d64",
        }
        for path, digest in pins.items():
            self.assertEqual(hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), digest)
            self.assertIn(digest, readme)
        self.assertIn("6 gains, 12 drops, 1 unchanged, 4 opposite", readme)
        self.assertIn("Opposite to median change", readme)
        self.assertIn("data and observation/retrieval dates are unchanged", readme)

    def test_additional_release_evidence_preserves_scope_and_pins(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        section = readme.split("**29 November 2026 — additional hosted edition.**", 1)[1].split("\n## ", 1)[0]
        for expected in (
            "d4a004954ec4fbf7ad82bd4293d96f7155a8fddd",
            "46237785859", "46237786330/job/141267541581",
            "d10a88e60547cdcd5f7c2dec0068ea0cde12e4b25a7ae6bae6d438406bf4f521",
            "45b96340b06b9fd07f3351cb47806e259dde7603e88d69e10d3b1ec88299e33b",
            "350 daily observations", "[maintainer-reported anonymous HTTP check](docs/PAGES_HTTP_RECEIPT_2026-11-29.md)",
            "Production visitor-flow for this revision is NOT_RUN",
            "under local HTTP", "not a production browser session",
            "not independently authenticated",
        ):
            self.assertIn(expected, section)
        self.assertEqual(hashlib.sha256((ROOT / FILES[3]).read_bytes()).hexdigest(),
                         "d7c844482a5c9f4a3d65b4052e477c360bdd437207764cfa471617db2f844ab6")

    def test_refresh_evidence_is_dated_and_not_fresh_production_acceptance(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        section = readme.split("**29 November 2026 — refreshed ten-title edition.**", 1)[1].split("\n## ", 1)[0]
        for expected in (
            "0155d346434566b5dc93e75788b8dbddab4e8a46",
            "46328801968", "46328802673",
            "9639ead21a8e89fbe9d596323a5cf3e4ff022ebcb7137483b801d76b92ea7733",
            "350 title-scoped daily request counts",
            "23 October–26 November 2026 UTC",
            "29 November 15:19:59 UTC",
            "8,334 and 5,317", "−329 and −849",
            "not unique people or verified historical page-ID continuity",
            "under local HTTP; no fresh anonymous HTTPS or production browser test",
        ):
            self.assertIn(expected, section)

    def test_dated_http_receipt_and_single_roadmap(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        receipt_path = "docs/PAGES_HTTP_RECEIPT_2026-11-29.md"
        receipt = (ROOT / receipt_path).read_text(encoding="utf-8")
        state = (ROOT / "control/STATE_AND_QUEUE.md").read_text(encoding="utf-8")
        self.assertIn("](" + receipt_path + ")", readme)
        self.assertIn("](../" + receipt_path + ")", state)
        self.assertIn("maintainer-reported observation", receipt)
        self.assertIn("Production visitor-flow: NOT_RUN", receipt)
        self.assertIn("under local HTTP, not public HTTPS", receipt)
        self.assertIn("Production visitor-flow remains NOT_RUN", state)
        self.assertIn("href=\"dayflare-10-2026-11-24.html\"", receipt)
        expected = {
            "(root; index.html)": "aff886b714831be9388c14b29f4928ca685f8d0a4b54baa9fccaa2086ea12f5c",
            "styles.css": "ef9924a9987c3c30f0fa0a857228debb395d395fdaf97370bc77b34491d7b470",
            "dayflare-10-2026-11-24.html": "d10a88e60547cdcd5f7c2dec0068ea0cde12e4b25a7ae6bae6d438406bf4f521",
            "dayflare-19-2026-11-23-v2.html": "45b96340b06b9fd07f3351cb47806e259dde7603e88d69e10d3b1ec88299e33b",
            "dayflare-19-2026-11-23-summary.html": "8045f27d478ee096adac09db35d35f767b45699aaf009483a206d4d617ef1d64",
        }
        observed = dict(re.findall(r"^\| ([^|]+?) \| 200 \| `([0-9a-f]{64})` \|$", receipt, re.M))
        self.assertEqual(observed, expected)
        milestone = readme.split("## Next public milestone", 1)[1].split("\n## ", 1)[0]
        self.assertIn("control/STATE_AND_QUEUE.md#strongest-next-tasks", milestone)
        self.assertNotIn("Next: publish the accepted mobile filter improvement", milestone)

    def test_expired_nov14_archive_has_git_retained_recovery_first(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        section = readme.split("## Inspect the earlier 30-title atlas (unpublished, offline)", 1)[1].split("\n## ", 1)[0]
        self.assertIn("no longer listed by Actions on 18 December 2026 UTC", " ".join(section.split()))
        self.assertLess(section.index("python -m tools.m1_30_reader --output dayflare-30-nov14-retained.html"),
                        section.index("Historical full-archive recipe (only if you already saved the original ZIP)"))
        self.assertIn("Neither route restores the full original archive or its browser screenshots", section)
        self.assertNotIn("/artifacts/14312401439", section)
        self.assertIn("86133de1ed074266b172c1aa682a4cdbbaa01b3799061e78d9f9acb37d00032d", section)
        self.assertIn("0473e8b52f90df70c227e648a06bbae1e833740844dff77f8c28ef1e32e2b0c4", section)
        for filename in ("M1_30_PRESERVATION.md", "M1_30_RETAINED_CANDIDATE.md", "M1_30_OFFLINE_READER.md"):
            doc = (ROOT / "docs" / filename).read_text(encoding="utf-8")
            self.assertIn("expired", doc)
            self.assertIn("no durable full original copy has been verified here", " ".join(doc.lower().split()))
            self.assertNotIn("/artifacts/14312401439", doc)
        for filename in ("m1-30-20261117-candidate.xz.b64", "m1-30-20261117-raw-pages.xz.b64", "m1-30-20261117-source-receipt.xz.b64"):
            self.assertTrue((ROOT / "evidence" / filename).is_file())

    def test_quickstart_links_to_existing_detail_headings(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        sections = [readme.split(heading, 1)[1].split("\n## ", 1)[0]
                    for heading in (ONLINE, OFFLINE)]
        online, offline = [re.findall(r"\]\(#([^)]+)\)", section)
                           for section in sections]
        self.assertEqual(online, ["public-hosting--verified-dated-atlas"])
        dec29 = "export-the-staged-29-december-daily-data-not-published"
        self.assertEqual(offline, [
            dec29,
            "try-the-expanded-atlas--30-measured-histories-21-nov-2026",
            "explore-a-separate-niche-atlas--19-measured-histories-23-nov-2026",
        ])
        self.assertIn(
            "\n### Export the staged 29 December daily data (not published)\n",
            sections[1],
        )
        anchors = online + offline
        # The Dec29 recovery target is H3; the three historical targets are H2.
        # GitHub omits punctuation, including the em dash, from these slugs.
        headings = re.findall(r"^#{2,3} (.+)$", readme, re.M)
        h2_headings = re.findall(r"^## (.+)$", readme, re.M)
        def slug(heading):
            return re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-")
        slugs = [slug(h) for h in headings]
        h2_slugs = [slug(h) for h in h2_headings]
        self.assertEqual(len(anchors), 4)
        self.assertEqual(len(set(anchors)), 4)
        for anchor in anchors:
            self.assertEqual(slugs.count(anchor), 1)
            if anchor != dec29:
                self.assertIn(anchor, h2_slugs)


if __name__ == "__main__":
    unittest.main()
