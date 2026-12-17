import csv
import hashlib
import io
import json
import unittest
from unittest.mock import patch

from tools import m1_30_joint_weekday as joint


def fixture():
    rows = []
    for i in range(30):
        for metric in joint.METRICS:
            for day in joint.DAYS:
                opposite = i == 0 or (i == 1 and day != 'Mon') or (i == 2 and day == 'Tue')
                rows.append(dict(project_page_id=f'{"en" if i < 15 else "ru"}.wikipedia:{i+1}', title=f'Title {i}', subject='culture', metric=metric, omitted_utc_weekday=day, earlier_delta='-1', later_delta='1' if opposite else '0', status='opposite' if opposite else 'zero_transition'))
    return rows


def encode(rows):
    out = io.StringIO(newline='')
    w = csv.DictWriter(out, fieldnames=joint.FIELDS)
    w.writeheader()
    w.writerows(rows)
    return out.getvalue().encode()


class JointWeekdayTests(unittest.TestCase):
    def test_categories_and_order(self):
        rows = fixture()
        result = joint.summarize(rows)
        self.assertEqual(result['category_counts'], dict(stable=1, full_sensitive=1, omission_only=1, none=27))
        self.assertEqual(list(result['scenario_counts'].values()), [2, 1, 3, 2, 2, 2, 2, 2])
        self.assertEqual(result, joint.summarize(reversed(rows)))

    def test_joint_requires_both_metrics_in_the_same_scenario(self):
        # Synthetic counterexamples: do not infer joint reversal from either
        # metric alone or from two reversals under different omissions.
        cases = {
            'en.wikipedia:1': ({'none', 'Mon'}, {'Tue'}),
            'en.wikipedia:2': ({'none', 'Wed'}, {'none', 'Wed', 'Thu'}),
            'en.wikipedia:3': ({'Fri', 'Sat'}, {'Fri', 'Sun'}),
            'en.wikipedia:4': (set(joint.DAYS), set(joint.DAYS)),
            'en.wikipedia:5': (set(joint.DAYS), set()),
        }
        rows = fixture()
        for r in rows:
            median, previous = cases.get(r['project_page_id'], (set(), set()))
            is_median = r['metric'] == 'median'
            opposite = r['omitted_utc_weekday'] in (median if is_median else previous)
            if opposite:
                # The metrics may point in opposite directions within each
                # window; each must reverse between the windows independently.
                a, b = ('-1/2', '3/2') if is_median else ('2', '-1')
                status = 'opposite'
            else:
                a, b, status = ('0', '0', 'same') if is_median else ('0', '-1', 'zero_transition')
            r.update(earlier_delta=a, later_delta=b, status=status)
        result = joint.summarize(rows)
        self.assertEqual(result['category_counts'], dict(stable=1, full_sensitive=1, omission_only=1, none=27))
        self.assertEqual(result['scenario_counts'], dict(zip(joint.DAYS, [2, 1, 1, 2, 1, 2, 1, 1])))
        by_id = {entry['project_page_id']: entry for entry in result['entries']}
        expected = {
            'en.wikipedia:1': ('none', []),
            'en.wikipedia:2': ('full_sensitive', ['none', 'Wed']),
            'en.wikipedia:3': ('omission_only', ['Fri']),
            'en.wikipedia:4': ('stable', list(joint.DAYS)),
            'en.wikipedia:5': ('none', []),
        }
        for identity, (category, scenarios) in expected.items():
            self.assertEqual((by_id[identity]['category'], by_id[identity]['joint_scenarios']), (category, scenarios))

    def test_reject_incomplete_duplicate_or_false_status(self):
        rows = fixture()
        for bad in (rows[:-1], rows + [rows[0]], [dict(rows[0], status='same'), *rows[1:]], [dict(rows[0], earlier_delta='-1/3'), *rows[1:]]):
            with self.assertRaises(ValueError):
                joint.summarize(bad)

    def test_absolute_floor_checks_all_four_signed_deltas(self):
        rows = fixture()
        for r in rows:
            if r['project_page_id'] == 'en.wikipedia:1':
                r.update(earlier_delta='-10', later_delta='10')
                if r['metric'] == 'median' and r['omitted_utc_weekday'] == 'Mon':
                    r['earlier_delta'] = '-19/2'
                if r['metric'] == 'previous_week' and r['omitted_utc_weekday'] == 'Tue':
                    r['later_delta'] = '9'
            elif r['project_page_id'] == 'en.wikipedia:2' and r['status'] == 'opposite':
                r.update(earlier_delta='-20', later_delta='20')
        result = joint.summarize(rows, absolute_floor=10)
        self.assertEqual(result['method'], 'joint-matched-weekday-absolute-floor-v1')
        self.assertEqual(result['absolute_floor_requests'], 10)
        self.assertEqual(result['category_counts'], dict(stable=0, full_sensitive=2, omission_only=0, none=28))
        self.assertEqual(list(result['scenario_counts'].values()), [2, 0, 1, 2, 2, 2, 2, 2])
        self.assertEqual(result, joint.summarize(reversed(rows), absolute_floor=10))
        self.assertEqual(joint.summarize(rows, absolute_floor=21)['category_counts']['none'], 30)
        for floor in (-1, True, 1.5, '10'):
            with self.assertRaises(ValueError):
                joint.summarize(rows, absolute_floor=floor)
        self.assertEqual(joint.summarize(rows), joint.summarize(rows, absolute_floor=0))

    def test_pinned_input_and_deterministic_output(self):
        raw = encode(fixture())
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            joint.render(raw)
        with patch.object(joint, 'PIN', hashlib.sha256(raw).hexdigest()):
            a = joint.render(raw)
            self.assertEqual(a, joint.render(raw))
            self.assertEqual(json.loads(a)['histories'], 30)
            self.assertEqual(a, joint.render(raw, absolute_floor=0))
            b = joint.render(raw, absolute_floor=2)
            self.assertEqual(json.loads(b)['category_counts']['none'], 30)
            self.assertEqual(b, joint.render(raw, absolute_floor=2))
            with self.assertRaises(ValueError):
                joint.render(raw + b' ')


if __name__ == '__main__':
    unittest.main()
