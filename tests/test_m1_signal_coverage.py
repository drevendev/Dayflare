"""Synthetic controls for the separate, unmeasured signal-coverage panel."""
import copy
from collections import Counter
from datetime import date
from pathlib import Path
import unittest

from tools.m1_additional_coverage import gate, load
from tools.m1_title_discovery import validate_curated

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / 'examples/m1_curated_signal_10_enru.json'
DAY = date(2026, 12, 4)


class SignalCoverageTests(unittest.TestCase):
    def setUp(self):
        self.panel = load(SEED)
        self.rows = validate_curated(self.panel, DAY)
        self.report = dict(requested_count=10, candidate_count=10, excluded_count=0,
                           attempts=[dict(project=r['project'], requested_title=r['title'],
                                          page_id=i, status='candidate')
                                     for i, r in enumerate(self.rows, 1)])
        self.selected = [dict(project=r['project'], title=r['title'], subject=r['subject'],
                              page_id=i) for i, r in enumerate(self.rows, 1)]
        self.handoff = dict(candidate_count=10, excluded_count=0,
                            metric_scope='title_scoped_views_not_stable_page_id_history')

    def test_distinct_balanced_unmeasured_candidates(self):
        self.assertEqual(Counter((r['project'], r['subject']) for r in self.rows),
                         Counter({(p, s): 1 for p in ('en.wikipedia', 'ru.wikipedia')
                                  for s in ('culture', 'books', 'games', 'science', 'sport')}))
        self.assertTrue(all(r['relation'] == 'ambiguous' for r in self.rows))
        for name in ('cross_subject_enru', 'expanded_30_enru', 'niche_20_enru',
                     'additional_10_enru'):
            old = load(ROOT / 'examples' / f'm1_curated_{name}.json')['pages']
            self.assertFalse({(r['project'], r['title']) for r in old}
                             & {(r['project'], r['title']) for r in self.rows})
            self.assertFalse({r['topic_id'] for r in old}
                             & {r['topic_id'] for r in self.rows})

    def test_exact_complete_cohort_only(self):
        gate(self.panel, self.report, self.selected, self.handoff)
        for field, value in (('page_id', 999), ('title', 'Replacement'),
                             ('subject', 'other')):
            selected = copy.deepcopy(self.selected)
            selected[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                gate(self.panel, self.report, selected, self.handoff)
        with self.assertRaises(ValueError):
            gate(self.panel, self.report, self.selected[:-1], self.handoff)

    def test_exclusion_and_wrong_metric_cannot_pass(self):
        report = copy.deepcopy(self.report)
        report['attempts'][0]['status'] = 'excluded'
        with self.assertRaises(ValueError):
            gate(self.panel, report, self.selected, self.handoff)
        with self.assertRaises(ValueError):
            gate(self.panel, self.report, self.selected,
                 dict(self.handoff, metric_scope='historical_identity'))

    def test_workflow_boundaries(self):
        workflow = (ROOT / '.github/workflows/m1-signal-coverage.yml').read_text()
        self.assertIn("github.ref == 'refs/heads/master'", workflow)
        self.assertIn('permissions:\n  contents: read', workflow)
        self.assertNotIn('schedule:', workflow)
        self.assertNotIn('refresh-gate', workflow)
        self.assertNotIn('refresh-source', workflow)
        self.assertIn('--retain-exclusions', workflow)
        self.assertIn('tools.m1_source_verify', workflow)
        self.assertIn('tools.rolling_pageview_source verify artifacts/additional-source', workflow)
        self.assertIn('cmp artifacts/additional-preview/index.html', workflow)
        self.assertIn('cmp artifacts/additional-preview/preview-manifest.json', workflow)
        self.assertIn('test_m1_signal_coverage.py', workflow)
        self.assertLess(workflow.index('gate(load(Path('),
                        workflow.index('tools.rolling_pageview_source collect'))
        self.assertIn('retention-days: 30', workflow)
