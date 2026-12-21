import csv
from hashlib import sha256
from io import StringIO
import unittest
from unittest.mock import patch

from lxml import html as html_parser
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
            page = html_parser.fromstring(html)
            self.assertEqual(page.xpath('//*[@id="cutoffs"]//a/@href'), ['#floor-0', '#floor-10', '#floor-11'])
            self.assertEqual(len(page.xpath('//details')), 3)
            self.assertFalse(page.xpath('//script | //iframe | //link | //img | //details[@open]'))
            self.assertIn(sha256(sweep).hexdigest(), page.text_content())
            self.assertIn(sha256(raw).hexdigest(), page.text_content())
            self.assertIn('not a public deployment', page.text_content())
            self.assertIn('None qualifying does not mean unchanged attention', page.text_content())
            for row in csv.DictReader(StringIO(sweep.decode('utf-8'), newline='')):
                panel = page.xpath('//*[@id=$panel_id]', panel_id='floor-' + row['absolute_floor_requests'])[0]
                counts = {cell.get('data-category'): cell.text_content() for cell in panel.xpath('.//*[@data-category]')}
                scenarios = {cell.get('data-scenario'): cell.text_content() for cell in panel.xpath('.//*[@data-scenario]')}
                self.assertEqual(counts, {key: row[key] for key, _ in reader.CATEGORIES})
                self.assertEqual(scenarios, {key: row[key] for key in reader.SCENARIOS})
                self.assertEqual(sum(map(int, counts.values())), 30)
                self.assertEqual(panel.xpath('.//div[contains(concat(" ", normalize-space(@class), " "), " bar ")]//span/@style'),
                                 ['flex:' + counts[key] for key, _ in reader.CATEGORIES])
            self.assertEqual(page.xpath('//*[@id="floor-0"]//*[@data-category="stable"]')[0].text_content(), '1')
            self.assertEqual(page.xpath('//*[@id="floor-11"]//*[@data-category="none"]')[0].text_content(), '30')

    def test_hosted_copy_preserves_every_count_and_default_offline_bytes(self):
        raw = synthetic_csv()
        with patch.object(joint, 'PIN', sha256(raw).hexdigest()):
            original = reader.render_html(raw)
            hosted = reader.render_hosted_html(raw)
            self.assertEqual(hosted, reader.render_hosted_html(raw))
            self.assertEqual(original, reader.render_html(raw))
            restored = hosted
            for before, after in reversed(reader.HOSTED_COPY):
                self.assertEqual(restored.count(after.encode()), 1)
                restored = restored.replace(after.encode(), before.encode())
            self.assertEqual(restored, original)
            page = html_parser.fromstring(hosted)
            self.assertIn('dated historical diagnostic · not a live feed', page.text_content())
            self.assertNotIn('not a public deployment', page.text_content())
            self.assertEqual(page.xpath('//*[@id="download-floor-sweep"][@download]/@href'),
                             ['joint-floors-30-2026-12-08.csv'])
            self.assertEqual(page.xpath('//a[@href="./"]/text()'), ['Back to Dayflare atlas'])
            self.assertEqual(len(page.xpath('//*[@data-category or @data-scenario]')), 60)
            self.assertFalse(page.xpath('//script | //iframe | //link | //img'))
            with self.assertRaises(ValueError):
                reader.render_hosted_html(raw + b' ')

    def test_reject_invalid_floors_and_changed_source(self):
        raw = synthetic_csv()
        with patch.object(joint, 'PIN', sha256(raw).hexdigest()):
            for bad in ([], [0, 0], [True], [-1], list(range(17))):
                with self.assertRaises(ValueError):
                    reader.render_html(raw, floors=bad)
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                reader.render_html(raw + b' ')
            page = html_parser.fromstring(reader.render_html(raw, floors=list(range(16))))
            self.assertEqual(len(page.xpath('//details')), 16)
            self.assertEqual(len(page.xpath('//*[@data-scenario]')), 128)


if __name__ == '__main__':
    unittest.main()
