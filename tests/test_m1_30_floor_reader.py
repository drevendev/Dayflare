import csv
from hashlib import sha256
from io import StringIO
import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup
from tools import m1_30_floor_reader as reader, m1_30_joint_weekday as joint


def synthetic_csv():
    out = StringIO(newline='')
    writer = csv.DictWriter(out, fieldnames=joint.FIELDS)
    writer.writeheader()
    for i in range(30):
        for metric in joint.METRICS:
            for day in joint.DAYS:
                opposite = i == 0 or (i == 1 and day != 'Mon') or (i == 2 and day == 'Tue')
                writer.writerow(dict(project_page_id=f'{"en" if i < 15 else "ru"}.wikipedia:{i+1}',
                                     title=f'Synthetic {i}', subject='culture', metric=metric,
                                     omitted_utc_weekday=day, earlier_delta='-10',
                                     later_delta='10' if opposite else '0',
                                     status='opposite' if opposite else 'zero_transition'))
    return out.getvalue().encode('utf-8')


class FloorReaderTests(unittest.TestCase):
    def test_exact_counts_navigation_and_no_script(self):
        raw = synthetic_csv()
        with patch.object(joint, 'PIN', sha256(raw).hexdigest()):
            floors = [11, 0, 10]
            html = reader.render_html(raw, floors=floors)
            self.assertEqual(html, reader.render_html(raw, floors=list(reversed(floors))))
            sweep = joint.render_floor_sweep(raw, floors=floors)
            page = BeautifulSoup(html, 'html.parser')
            self.assertEqual([a['href'] for a in page.select('#cutoffs a')], ['#floor-0', '#floor-10', '#floor-11'])
            self.assertEqual(len(page.select('details')), 3)
            self.assertFalse(page.select('script, iframe, link, img, details[open]'))
            self.assertIn(sha256(sweep).hexdigest(), page.get_text())
            self.assertIn(sha256(raw).hexdigest(), page.get_text())
            self.assertIn('not a public deployment', page.get_text())
            self.assertIn('None qualifying does not mean unchanged attention', page.get_text())
            for row in csv.DictReader(StringIO(sweep.decode('utf-8'), newline='')):
                panel = page.select_one('#floor-' + row['absolute_floor_requests'])
                counts = {cell['data-category']: cell.get_text() for cell in panel.select('[data-category]')}
                scenarios = {cell['data-scenario']: cell.get_text() for cell in panel.select('[data-scenario]')}
                self.assertEqual(counts, {key: row[key] for key, _ in reader.CATEGORIES})
                self.assertEqual(scenarios, {key: row[key] for key in reader.SCENARIOS})
                self.assertEqual(sum(map(int, counts.values())), 30)
                self.assertEqual([span['style'] for span in panel.select('.bar span')],
                                 ['flex:' + counts[key] for key, _ in reader.CATEGORIES])
            self.assertEqual(page.select_one('#floor-0 [data-category=stable]').get_text(), '1')
            self.assertEqual(page.select_one('#floor-11 [data-category=none]').get_text(), '30')

    def test_reject_invalid_floors_and_changed_source(self):
        raw = synthetic_csv()
        with patch.object(joint, 'PIN', sha256(raw).hexdigest()):
            for bad in ([], [0, 0], [True], [-1], list(range(17))):
                with self.assertRaises(ValueError):
                    reader.render_html(raw, floors=bad)
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                reader.render_html(raw + b' ')
            page = BeautifulSoup(reader.render_html(raw, floors=list(range(16))), 'html.parser')
            self.assertEqual(len(page.select('details')), 16)
            self.assertEqual(len(page.select('[data-scenario]')), 128)


if __name__ == '__main__':
    unittest.main()
