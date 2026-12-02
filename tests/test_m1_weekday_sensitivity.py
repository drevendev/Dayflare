import unittest
from tools.m1_weekday_sensitivity import diagnose, extract, render, START, IDS
from datetime import timedelta
from hashlib import sha256
from unittest.mock import patch


class WeekdayTests(unittest.TestCase):
    def test_flat_and_broad_lift(self):
        self.assertFalse(diagnose([1]*35)['median']['direction_sensitive'])
        result = diagnose([1]*28 + [2]*7)
        self.assertEqual(result['median'], {'original': '7', 'min': '6', 'max': '6', 'direction_sensitive': False})

    def test_single_day_spike(self):
        result = diagnose([1]*34 + [10])
        for metric in ('median', 'adjacent'):
            self.assertEqual(result[metric], {'original': '9', 'min': '0', 'max': '9', 'direction_sensitive': True})

    def test_invalid(self):
        for data in ([0]*34, [0]*34+[-1], [0]*34+[True], [0]*34+[float('nan')]):
            with self.subTest(data=data), self.assertRaises(ValueError):
                diagnose(data)

    def test_real_curling_regression(self):
        result = diagnose([399,428,587,557,569,531,593,611,509,464,418,470,580,410,444,451,438,574,487,428,397,446,436,454,535,521,426,498,478,572,445,612,462,2194,870])
        self.assertEqual(result['median'], {'original':'2244','min':'553','max':'4589/2','direction_sensitive':False})
        self.assertEqual(result['adjacent'], {'original':'2317','min':'549','max':'2376','direction_sensitive':False})
        self.assertEqual(result['omissions'][5], {'weekday':'Friday','median':'553','adjacent':'549'})

    def test_synthetic_extraction_and_render(self):
        raw = ''.join(f'<h3 id="heading-{key}"{lang}>Synthetic &lt;x&gt;</h3>' + ''.join(
            f'<tr id="day-{key}-{d}"><th scope="row">{d}</th><td>1</td></tr>'
            for d in ((START+timedelta(days=i)).isoformat() for i in range(35))) for key in sorted(IDS) for lang in (' lang="ru"' if "-ru-" in key else "",)).encode()
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            extract(raw)
        with patch('tools.m1_weekday_sensitivity.PIN', sha256(raw).hexdigest()):
            result = extract(raw)
            self.assertEqual(len(result['rows']), 10)
            html = render(result)
            self.assertEqual(html, render(result))
            self.assertIn('Synthetic &lt;x&gt;', html)
            self.assertNotIn('Synthetic <x>', html)
            self.assertEqual(html.count('<caption>'), 10)
            self.assertEqual(html.count('<span lang="ru">Synthetic &lt;x&gt;</span> · RU</h2>'), 5)
            self.assertEqual(html.count('<span lang="en">Synthetic &lt;x&gt;</span> · EN</h2>'), 5)
            self.assertIn('<html lang="en">', html)
            self.assertIn('dated historical diagnostic', html)
            self.assertNotIn('offline diagnostic', html)
            self.assertEqual(result, extract(raw))
        incomplete = raw.replace(b'<td>1</td>', b'<td>?</td>', 1)
        with patch('tools.m1_weekday_sensitivity.PIN', sha256(incomplete).hexdigest()), self.assertRaises(ValueError):
            extract(incomplete)
