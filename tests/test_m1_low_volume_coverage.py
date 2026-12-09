"""Offline contracts for the distinct, unmeasured low-volume candidate panel."""
from collections import Counter
from datetime import date
from pathlib import Path
import copy
import unittest

from tools.m1_additional_coverage import gate, load
from tools.m1_title_discovery import validate_curated

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / 'examples/m1_curated_low_volume_10_enru.json'


class LowVolumeCoverageTests(unittest.TestCase):
    def setUp(self):
        self.panel = load(SEED)
        self.rows = validate_curated(self.panel, date(2026, 12, 9))
        self.report = dict(requested_count=10, candidate_count=10, excluded_count=0,
                           attempts=[dict(project=r['project'], requested_title=r['title'],
                                          page_id=i, status='candidate')
                                     for i, r in enumerate(self.rows, 1)])
        self.selected = [dict(project=r['project'], title=r['title'], subject=r['subject'],
                              page_id=i) for i, r in enumerate(self.rows, 1)]
        self.handoff = dict(candidate_count=10, excluded_count=0,
                            metric_scope='title_scoped_views_not_stable_page_id_history')

    def test_new_balanced_editorial_cells(self):
        self.assertEqual(Counter((r['project'], r['subject']) for r in self.rows),
                         Counter({(p, s): 1 for p in ('en.wikipedia', 'ru.wikipedia')
                                  for s in ('culture', 'books', 'games', 'science', 'sport')}))
        self.assertTrue(all(r['relation'] == 'ambiguous' for r in self.rows))
        for name in ('cross_subject_enru', 'expanded_30_enru', 'niche_20_enru',
                     'additional_10_enru', 'signal_10_enru'):
            old = load(ROOT / 'examples' / f'm1_curated_{name}.json')['pages']
            self.assertFalse({(r['project'], r['title']) for r in old}
                             & {(r['project'], r['title']) for r in self.rows})
            self.assertFalse({r['topic_id'] for r in old}
                             & {r['topic_id'] for r in self.rows})

    def test_exact_complete_panel_and_exclusions(self):
        gate(self.panel, self.report, self.selected, self.handoff)
        for field, value in (('page_id', 999), ('title', 'Replacement'),
                             ('subject', 'other')):
            selected = copy.deepcopy(self.selected)
            selected[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                gate(self.panel, self.report, selected, self.handoff)
        with self.assertRaises(ValueError):
            gate(self.panel, self.report, self.selected[:-1], self.handoff)
        report = copy.deepcopy(self.report)
        report['attempts'][0]['status'] = 'excluded'
        with self.assertRaises(ValueError):
            gate(self.panel, report, self.selected, self.handoff)

    def test_bounded_reuse_and_distinct_artifacts(self):
        caller = (ROOT / '.github/workflows/m1-low-volume-coverage.yml').read_text()
        worker = (ROOT / '.github/workflows/m1-signal-coverage.yml').read_text()
        for workflow in (caller, worker):
            self.assertIn("github.ref == 'refs/heads/master'", workflow)
            self.assertIn('permissions:\n  contents: read', workflow)
            self.assertNotIn('schedule:', workflow)
        self.assertIn('uses: ./.github/workflows/m1-signal-coverage.yml', caller)
        self.assertIn('cohort: low-volume', caller)
        self.assertIn('workflow_call:', worker)
        self.assertIn("inputs.cohort || 'signal'", worker)
        self.assertIn("'examples/m1_curated_low_volume_10_enru.json'", worker)
        self.assertIn("'examples/m1_curated_signal_10_enru.json'", worker)
        self.assertIn("'m1-low-volume' || 'm1-signal'", worker)
        self.assertEqual(worker.count('"$PANEL_FILE" artifacts/additional-title'), 2)
        self.assertIn("gate(load(Path(os.environ['PANEL_FILE']))", worker)
        self.assertLess(worker.index('Reject unknown cohort'), worker.index('Discover exact current titles'))
        self.assertLess(worker.index('gate(load(Path('), worker.index('tools.rolling_pageview_source collect'))
        self.assertIn('tools.rolling_pageview_source verify-failure', worker)
        self.assertIn('tools.m1_additional_coverage source artifacts', worker)
        self.assertIn('cmp artifacts/additional-preview/index.html', worker)
        self.assertIn('cmp artifacts/additional-preview/preview-manifest.json', worker)
        self.assertEqual(worker.count('name: ${{ env.ARTIFACT_PREFIX }}-'), 6)
        self.assertIn('retention-days: 30', worker)
