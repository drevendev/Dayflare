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

    def test_reject_incomplete_duplicate_or_false_status(self):
        rows = fixture()
        for bad in (rows[:-1], rows + [rows[0]], [dict(rows[0], status='same'), *rows[1:]], [dict(rows[0], earlier_delta='-1/3'), *rows[1:]]):
            with self.assertRaises(ValueError):
                joint.summarize(bad)

    def test_pinned_input_and_deterministic_output(self):
        raw = encode(fixture())
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            joint.render(raw)
        with patch.object(joint, 'PIN', hashlib.sha256(raw).hexdigest()):
            a = joint.render(raw)
            self.assertEqual(a, joint.render(raw))
            self.assertEqual(json.loads(a)['histories'], 30)
            with self.assertRaises(ValueError):
                joint.render(raw + b' ')


if __name__ == '__main__':
    unittest.main()
