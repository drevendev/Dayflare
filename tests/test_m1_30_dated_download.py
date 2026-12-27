"""Pin the accepted, dated offline HTML; not a live Pages release."""
from hashlib import sha256
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
RELATIVE = "downloads/dayflare-30-2026-11-21.html"
HTML_PIN = "91b9f7921dfb371747f19327d7f71a00e0f19900a3422310f1c68416abeee8f4"


class DatedDownloadTests(unittest.TestCase):
    def test_accepted_historical_bytes(self):
        # This immutable archive pins the independently reviewed historical
        # output, not all future renderer versions.
        raw = (ROOT / RELATIVE).read_bytes()
        self.assertEqual(len(raw), 464272)
        self.assertEqual(sha256(raw).hexdigest(), HTML_PIN)

    def test_readme_prioritizes_dated_download(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        first = readme.split("## Explore the newest retained observations", 1)[0]
        url = "https://raw.githubusercontent.com/drevendev/Dayflare/master/" + RELATIVE
        self.assertIn(url, first)
        self.assertIn(HTML_PIN, first)
        self.assertIn("no sign-in or build required", first)
        self.assertIn("not a new public release or live site", first)
        self.assertLess(first.index(url), first.index("artifact 14979370888"))
        self.assertIn("expired on 9 December 2026 at 00:23:51 UTC", first)
        self.assertIn("expired on 10 December 2026 at 07:21:04 UTC", first)
        receipt = "https://github.com/drevendev/Dayflare/issues/12#issuecomment-7599287120"
        self.assertEqual(first.count(receipt), 2)
        self.assertEqual(first.count("not a public archive download or fresh browser acceptance"), 2)
        self.assertNotIn("independent repository-side verification remains outstanding", first)
        self.assertIn(receipt, (ROOT / "control/STATE_AND_QUEUE.md").read_text(encoding="utf-8"))
        for artifact in ("14979370888", "15095526200"):
            self.assertNotIn("/artifacts/" + artifact, readme)
        self.assertIn("dfb41cebe4cf324cb63a32e2d88f0489d2a44600782409c6ba6b2e96bb9b44ba", first)
        self.assertIn("da0126be5e76912092cfd207847bd343df0e9858523f1de44cfd43669cfbb3d5", first)
        self.assertNotIn("/artifacts/14935003422", readme)
        self.assertIn("artifact 14935003422 expired on", first)
        self.assertIn("issuecomment-8009304626", first)
        self.assertIn("only if you already saved the original", first)
        self.assertNotIn("/artifacts/15090355289", readme)
        self.assertIn("artifact 15090355289) expired on", first)
        self.assertIn("26 December 2026 at 05:24:58 UTC", first)
        self.assertIn("https://github.com/drevendev/Dayflare/actions/runs/45761192308", first)
        self.assertIn("122d1d43246d8d34afcef6b2721cc5aeb805c19458d0a4ef86f898bf6aaf5a45", first)
        self.assertIn("Use the Git-retained restore command above", first)
        self.assertLess(first.index("python -m tools.m1_niche_replay restore"),
                        first.index("artifact 15090355289) expired on"))
        self.assertIn("python -m tools.m1_30_source_capsule replay", first)
        self.assertIn("python -m tools.m1_niche_replay restore", first)


if __name__ == "__main__":
    unittest.main()
