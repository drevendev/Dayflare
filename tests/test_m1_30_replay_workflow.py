"""Structural contract for the read-only archived-source replay, not runtime proof."""
from pathlib import Path
import unittest


WORKFLOW = Path(__file__).resolve().parents[1] / '.github/workflows/m1-30-replay-acceptance.yml'


class ReplayWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding='utf-8')

    def test_scoped_read_only_triggers(self):
        self.assertIn('permissions:\n  contents: read\n  actions: read', self.text)
        self.assertIn('github.ref == \'refs/heads/master\'', self.text)
        self.assertIn('github.event.pull_request.head.repo.full_name == github.repository', self.text)
        self.assertIn('persist-credentials: false', self.text)
        self.assertIn('paths:\n      - .github/workflows/m1-30-replay-acceptance.yml', self.text)
        for forbidden in ('schedule:', 'pull_request_target:', ': write', 'git push',
                          'deploy-pages', 'rolling_pageview_source collect', '--location-trusted'):
            self.assertNotIn(forbidden, self.text)

    def test_bounded_pinned_original_and_explicit_manual_inputs(self):
        self.assertIn('inputs.artifact_id', self.text)
        self.assertIn('inputs.expected_sha256', self.text)
        self.assertIn('16575152557', self.text)
        self.assertIn('c2987debc6b81e61b4cbddb37c7d670b9e2e38eaf183e51d5d05e316f80d64e3', self.text)
        self.assertIn('--max-time 60 --max-filesize 4194304', self.text)
        self.assertIn('^[1-9][0-9]{0,19}$', self.text)
        self.assertIn('^[0-9a-f]{64}$', self.text)
        self.assertIn('sha256sum --check', self.text)
        self.assertNotIn('unzip ', self.text)
        self.assertEqual(self.text.count('GH_TOKEN:'), 1)

    def test_replay_and_browser_gate_before_success_only_retention(self):
        self.assertEqual(self.text.count('python -m tools.m1_30_replay'), 6)
        for path in ('index.html', 'preview-manifest.json'):
            self.assertIn(f'cmp artifacts/replay/{path} artifacts/repeat/{path}', self.text)
        browser = self.text.index('python tests/m1/browser_30_source_artifact.py')
        retain = self.text.index('uses: actions/upload-artifact@v4')
        self.assertLess(browser, retain)
        self.assertIn('if: success()\n        uses: actions/upload-artifact@v4', self.text)
        self.assertIn('artifacts/replay-browser/', self.text)
        self.assertNotIn('--render-only', self.text)
        self.assertIn('--source-zip artifacts/original.zip', self.text)
        self.assertIn('--expected-sha256 "$(cat artifacts/original.sha256)"', self.text)
        script = (WORKFLOW.parents[2] / 'tests/m1/browser_30_source_artifact.py').read_text(encoding='utf-8')
        for needle in ('sha256(candidate_raw).hexdigest() == manifest["candidate_sha256"]',
                       'for width in (320, 390, 1280)', 'median(weeks[:4])',
                       'assert_pair_charts(page, (en, ru))', 'capture("restored-pair", charts)',
                       '"#compare-daily-csv"', '"#atlas-filter-warning"', '"source_interactions": interactions'):
            self.assertIn(needle, script)

    def test_real_feedback_edition_is_separate_and_fully_checked(self):
        self.assertEqual(self.text.count('--source-feedback >'), 2)
        for path in ('index.html', 'preview-manifest.json'):
            self.assertIn(f'cmp artifacts/feedback/{path} artifacts/feedback-repeat/{path}', self.text)
        self.assertIn("assert new.replace(link, b'') == old", self.text)
        self.assertIn('assert current == previous', self.text)
        feedback_gate = self.text.index('python tests/m1/browser_30_source_artifact.py artifacts/feedback')
        self.assertLess(feedback_gate, self.text.index('uses: actions/upload-artifact@v4'))
        self.assertIn('--require-source-feedback', self.text)
        self.assertIn('artifacts/feedback-browser/', self.text)
        self.assertIn('m1-30-feedback-replay-', self.text)
        script = (WORKFLOW.parents[2] / 'tests/m1/browser_30_source_artifact.py').read_text(encoding='utf-8')
        for needle in ('for enabled in (False, True)', 'expect(link).to_be_focused()',
                       "el.matches(':focus-visible')", 'sha256(response.body()).hexdigest()',
                       '"source_feedback": feedback', 'feedback = check_feedback('):
            self.assertIn(needle, script)

    def test_historical_candidate_keeps_local_variants_and_has_own_gate(self):
        self.assertEqual(self.text.count('--source-feedback --historical-edition >'), 2)
        for path in ('index.html', 'preview-manifest.json'):
            self.assertIn(f'cmp artifacts/historical/{path} artifacts/historical-repeat/{path}', self.text)
        self.assertIn('assert new == expected', self.text)
        self.assertIn('HOSTED_EDITION_CANDIDATE_NOT_PUBLISHED', self.text)
        start = self.text.index('      - name: Prepare and verify a distinct historical-hosted candidate')
        section = self.text[start:]
        self.assertIn('--require-source-feedback --historical-edition', section)
        self.assertIn('artifacts/historical-browser/', section)
        self.assertIn('if: success()', section)
        self.assertLess(section.index('browser_30_source_artifact.py'), section.index('actions/upload-artifact'))
        self.assertIn('m1-30-feedback-replay-', self.text[:start])
        script = (WORKFLOW.parents[2] / 'tests/m1/browser_30_source_artifact.py').read_text(encoding='utf-8')
        for needle in ('historical edition requires exact source and HTTP',
                       'HISTORICAL SNAPSHOT — UPSTREAM ORIGIN NOT INDEPENDENTLY VERIFIED',
                       'A dated snapshot is not a live feed.', '"historical_edition": True'):
            self.assertIn(needle, script)


    def test_exact_weekday_reader_uses_existing_pins_and_native_browser(self):
        start = self.text.index('      - name: Reproduce exact matched-weekday reader')
        section = self.text[start:]
        for required in ('--earlier-capsule', 'evidence/m1-30-20261124-source.xz.b64',
                         'cc8e89f898de942e09678c762c9ea415b0dba211de7de455e842ef9a00bb9b0f',
                         '7f18c1b5efdfc5ac8646eecf839bba2b96c28fae6b0ac529793d0237128ac752',
                         'cmp artifacts/weekday-reversals.csv artifacts/weekday-repeat.csv',
                         'cmp artifacts/weekday-reader/index.html artifacts/weekday-repeat/index.html',
                         'browser_30_weekday_reversals.py', 'success() &&',
                         'artifacts/weekday-browser/', 'if-no-files-found: error'):
            self.assertIn(required, section)
        self.assertLess(section.index('sha256sum --check'), section.index('browser_30_weekday_reversals.py'))
        self.assertLess(section.index('browser_30_weekday_reversals.py'), section.index('actions/upload-artifact'))
        for forbidden in ('curl ', 'GH_TOKEN:', 'artifacts/original.zip\n', 'deploy-pages', 'git push'):
            self.assertNotIn(forbidden, section)
        script = (WORKFLOW.parents[2] / 'tests/m1/browser_30_weekday_reversals.py').read_text(encoding='utf-8')
        for required in ('java_script_enabled=False', 'response.body()', 'to_be_focused()',
                         'to_have_count(480)', 'article["panels"] == expected', '(320, 700)',
                         '(390, 844)', '(1280, 900)', 'assert not external and not errors',
                         'focus_caption_clearance(first, first_table)',
                         'focus_caption_clearance(second, second_table)',
                         'geometry["clearance"] >= 1',
                         'capture("focused-open-card", page.locator("article").first)'):
            self.assertIn(required, script)


    def test_real_dual_capsule_gate_is_pinned_and_ephemeral(self):
        start = self.text.index('      - name: Verify both exact CSVs from two source capsules')
        end = self.text.index('      - name: Check exact weekday reader in native Chromium', start)
        lane = self.text[start:end]
        for required in ('tmp=$(mktemp -d)', "trap 'rm -rf -- \"$tmp\"' EXIT",
                         'tools.m1_30_source_capsule pack artifacts/original.zip',
                         'd073af418e7f6674926c6dad82dee23aecd82fa49739c6095d5ebd74fbe5f22e',
                         '--earlier-capsule --later-capsule --comparison-only',
                         'cmp artifacts/window-comparison.csv "$tmp/comparison.csv"',
                         'cmp artifacts/weekday-reversals.csv "$tmp/weekday.csv"',
                         '4f6399a4760aa4a1b621fa3445390f5ed03c61b49e45c9fa4764fc4bc471e1ce',
                         'cc8e89f898de942e09678c762c9ea415b0dba211de7de455e842ef9a00bb9b0f'):
            self.assertIn(required, lane)
        command = ('python -m tools.m1_30_window_weekday '
                   'evidence/m1-30-20261124-source.xz.b64 "$capsule" ')
        flags = ' --earlier-capsule --later-capsule'
        for output, mode, accepted in (
            ('comparison.csv', ' --comparison-only', 'artifacts/window-comparison.csv'),
            ('weekday.csv', '', 'artifacts/weekday-reversals.csv'),
            ('comparison.html', ' --comparison-html',
             'artifacts/window-comparison-browser/historical.html'),
        ):
            invocation = command + f'"$tmp/{output}"' + flags + mode
            parity = f'cmp {accepted} "$tmp/{output}"'
            self.assertEqual(lane.splitlines().count('          ' + invocation), 1)
            self.assertEqual(lane.splitlines().count('          ' + parity), 1)
            self.assertLess(lane.index(invocation), lane.index(parity))
        capsule_atlas = ('python -m tools.m1_30_source_capsule replay "$capsule" "$tmp/historical-atlas" '
                         '--original-sha256 "$(cat artifacts/original.sha256)" '
                         '--capsule-sha256 d073af418e7f6674926c6dad82dee23aecd82fa49739c6095d5ebd74fbe5f22e '
                         '--source-feedback --historical-edition')
        self.assertEqual(lane.splitlines().count('          ' + capsule_atlas), 1)
        for name in ('index.html', 'preview-manifest.json'):
            parity = f'cmp artifacts/historical/{name} "$tmp/historical-atlas/{name}"'
            self.assertEqual(lane.splitlines().count('          ' + parity), 1)
            self.assertLess(lane.index(capsule_atlas), lane.index(parity))
        self.assertLess(lane.index('sha256sum --check'), lane.index(capsule_atlas))
        self.assertEqual(lane.count('--earlier-capsule --later-capsule'), 3)
        self.assertEqual(lane.count('sha256sum --check'), 3)
        self.assertLess(lane.index('sha256sum --check'), lane.index('tools.m1_30_window_weekday'))
        for forbidden in ('upload-artifact', 'curl ', 'GH_TOKEN:', 'git push'):
            self.assertNotIn(forbidden, lane)


class RetainedReplayWorkflowTests(unittest.TestCase):
    def test_historical_window_reader_has_pinned_replay_and_native_browser(self):
        text = WORKFLOW.read_text(encoding='utf-8')
        start = text.index('      - name: Reproduce exact historical window comparison twice')
        end = text.index('      - name: Prepare and verify a distinct historical-hosted candidate', start)
        lane = text[start:end]
        for required in ('--earlier-capsule --comparison-only',
                         'evidence/m1-30-20261124-source.xz.b64',
                         '4f6399a4760aa4a1b621fa3445390f5ed03c61b49e45c9fa4764fc4bc471e1ce',
                         '08e18e748487ac8d9d5776a1ed43d0a18fdd4d9e5434488b5f37d7e438eb6d0b',
                         'cmp artifacts/window-comparison.csv artifacts/window-comparison-repeat.csv',
                         '--historical-csv artifacts/window-comparison.csv --output artifacts/window-comparison-browser',
                         'success() &&', 'if-no-files-found: error'):
            self.assertIn(required, lane)
        self.assertEqual(lane.count('--earlier-capsule --comparison-only'), 2)
        self.assertLess(lane.index('sha256sum --check'), lane.index('browser_30_window_reader.py'))
        self.assertLess(lane.index('browser_30_window_reader.py'), lane.index('actions/upload-artifact'))
        for forbidden in ('curl ', 'GH_TOKEN:', 'artifacts/original.zip\n', 'git push', 'deploy-pages'):
            self.assertNotIn(forbidden, lane)
        script = (WORKFLOW.parents[2] / 'tests/m1/browser_30_window_reader.py').read_text(encoding='utf-8')
        for required in ('4f6399a4760aa4a1b621fa3445390f5ed03c61b49e45c9fa4764fc4bc471e1ce', '08e18e748487ac8d9d5776a1ed43d0a18fdd4d9e5434488b5f37d7e438eb6d0b',
                         '[8, 6, 5, 11]', 'java_script_enabled=False', 'response.body()',
                         'first discovery action must fit', 'for width in (320, 390, 1280)',
                         'assert not foreign', 'Historical offline comparison — not published'):
            self.assertIn(required, script)

    def test_git_retained_replay_browser_and_success_only_artifact(self):
        root = WORKFLOW.parents[2]
        workflow = (root / '.github/workflows/m1-validation.yml').read_text(encoding='utf-8')
        self.assertIn('permissions:\n  contents: read\njobs:', workflow)
        self.assertNotIn('contents: write', workflow)
        self.assertNotIn('actions: read', workflow)
        self.assertNotIn('GH_TOKEN:', workflow)
        start = workflow.index('      - name: Rebuild retained Nov 21 30-title atlas')
        end = workflow.index('      - name: Verify identity-history evidence', start)
        section = workflow[start:end]
        for required in (
            'python -m tools.m1_30_source_capsule replay',
            'evidence/m1-30-20261124-source.xz.b64',
            '1721869d687dd5f1b08b9ba9dcd963f8477299151f7f1c5f24090222c14fc305',
            '10d7fa4ed4b7c2bdab98d3c7d4c64a70d12b27aa15df5d4fd67f16194b93c543',
            'python tests/m1/browser_30_source_artifact.py artifacts/m1-30-20261121-local artifacts/m1-30-20261121-browser',
            'if: success()',
            'artifacts/m1-30-20261121-replay.json',
            'artifacts/m1-30-20261121-browser/',
            'if-no-files-found: error',
        ):
            self.assertIn(required, section)
        self.assertLess(section.index('source_capsule replay'), section.index('browser_30_source_artifact.py'))
        self.assertLess(section.index('browser_30_source_artifact.py'), section.index('actions/upload-artifact'))
        for forbidden in ('curl ', '--render-only', 'deploy-pages', 'git push', '14935003422'):
            self.assertNotIn(forbidden, section)


if __name__ == '__main__':
    unittest.main()
