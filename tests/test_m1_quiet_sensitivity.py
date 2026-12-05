import unittest
from tools import m1_quiet_sensitivity as quiet


class QuietSensitivityTests(unittest.TestCase):
    def test_return_and_first_flare_are_distinct(self):
        p = (20, 2, 4)
        self.assertTrue(quiet.assess([100, 100, 30, 50, 100], p)["matched"])
        self.assertFalse(quiet.assess([0, 0, 0, 0, 100], p)["earlier_activity"])
        self.assertFalse(quiet.assess([1, 1, 0, 0, 100], p)["matched"])
        self.assertFalse(quiet.assess([0, 200, 0, 0, 100], p)["matched"])

    def test_boundary_and_distinct_quiet_recovery_gates(self):
        self.assertTrue(quiet.assess([21, 22, 10, 10, 22], (20, 2, 4))["matched"])
        self.assertFalse(quiet.assess([21, 22, 10, 11, 22], (20, 2, 4))["quiet"])
        self.assertFalse(quiet.assess([100, 100, 75, 75, 75], (20, 3, 3))["matched"])
        self.assertEqual(quiet.assess([100, 100, 30, 30, 74], (20, 2, 3)),
                         {"earlier_activity": True, "quiet": True, "matched": False})

    def test_missing_and_invalid_are_not_zero(self):
        for weeks in ([1]*4, [1]*6, [1, 1, None, 1, 1], [True]*5, [-1]*5, [2**53]*5):
            with self.subTest(weeks=weeks), self.assertRaises(ValueError):
                quiet.assess(weeks, (20, 2, 3))
        with self.assertRaises(ValueError):
            quiet.assess([1]*5, (0, 2, 3))

    def test_real_weekly_projection(self):
        # Independently transcribed from the pinned Dec 1 signal reader's daily tables.
        # This is a calculation regression, not an upstream retrieval or source-byte test.
        weeks = [[3464,3283,4278,2979,2997], [490,569,608,561,917], [431,446,479,484,474],
                 [790,894,971,734,778], [810,728,800,809,726], [760,812,940,828,760],
                 [72,80,75,68,52], [128,99,118,121,112], [92,32,62,52,48], [56,49,55,62,73]]
        profiles = quiet.summarize([{"id": str(i), "weeks": w} for i, w in enumerate(weeks)])
        self.assertEqual(len(profiles), 12)
        self.assertEqual([p["eligible"] for p in profiles], [10]*6 + [6]*6)
        self.assertTrue(all(p["quiet"] == 0 and p["matches"] == [] for p in profiles))

    def test_render_keeps_evidence_and_exploratory_scope(self):
        rows = [{"id": "detail-en-wikipedia-4444", "title": "A & B", "weeks": [100,100,30,30,100]}]
        report = {"source": "https://example.org/atlas.html", "source_html_sha256": "a"*64,
                  "observation_start": "2026-10-28", "observation_end": "2026-12-01",
                  "title_histories": 1, "daily_observations": 35, "rows": rows,
                  "profiles": quiet.summarize(rows)}
        html = quiet.render(report)
        self.assertIn("Hypothetical profiles only", html)
        self.assertIn('<span lang="en">A &amp; B</span>', html)
        self.assertIn("https://example.org/atlas.html#detail-en-wikipedia-4444", html)
        self.assertEqual(html.count('<table>'), 2)
        self.assertEqual(html, quiet.render(report))
        self.assertIn("8 of 12 experimental profiles found a match.", html)
        self.assertIn("1 of 1 selected title histories matched at least one profile.", html)
        self.assertLess(html.index('id="quiet-outcome"'), html.index("<table>"))
        self.assertEqual(html.count('aria-describedby="table-guide"'), 2)

    def test_summary_deduplicates_titles_and_reports_zero(self):
        rows = [{"id": "detail-ru-wikipedia-42", "title": "Тест", "weeks": [100,100,30,30,100]},
                {"id": "detail-en-wikipedia-43", "title": "Steady", "weeks": [100]*5}]
        report = {"source": "https://example.org/atlas.html", "source_html_sha256": "a"*64,
                  "observation_start": "2026-10-28", "observation_end": "2026-12-01",
                  "title_histories": 2, "daily_observations": 70, "rows": rows,
                  "profiles": quiet.summarize(rows)}
        html = quiet.render(report)
        self.assertIn("8 of 12 experimental profiles found a match.", html)
        self.assertIn("1 of 2 selected title histories matched at least one profile.", html)
        self.assertIn('<span lang="ru">Тест</span>', html)
        rows[0]["weeks"] = [100]*5
        report["profiles"] = quiet.summarize(rows)
        html = quiet.render(report)
        self.assertIn("0 of 12 experimental profiles found a match.", html)
        self.assertIn("0 of 2 selected title histories matched at least one profile.", html)


if __name__ == "__main__":
    unittest.main()
