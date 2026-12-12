"""Standard-library structural checks for the historical read-only web atlas."""
from html.parser import HTMLParser
from pathlib import Path
import hashlib
import json
import re
import unittest
import zipfile

ROOT=Path(__file__).resolve().parents[1]
SITE=ROOT/'site'

class Scan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=set()
        self.duplicates=set()
        self.tags=[]
        self.controls=[]
        self.label_count=0
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        self.tags.append((tag,d))
        if 'id' in d:
            if d['id'] in self.ids:self.duplicates.add(d['id'])
            self.ids.add(d['id'])
        if tag=='label':self.label_count+=1
        if tag in ('button','input','select'):self.controls.append((tag,d))

class StaticContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html=(SITE/'index.html').read_text(encoding='utf-8')
        cls.js=(SITE/'app.js').read_text(encoding='utf-8')
        cls.css=(SITE/'styles.css').read_text(encoding='utf-8')
        cls.doc=Scan();cls.doc.feed(cls.html)

    def test_single_semantic_landmarks_and_all_javascript_targets(self):
        self.assertFalse(self.doc.duplicates)
        for tag in ('main','header','footer','noscript'):
            self.assertTrue(any(t==tag for t,a in self.doc.tags),tag)
        for ident in ('discover','cards','status','empty','clear','retry','edition','subject','query','detail','history','spark','comparison','compare-select','copy','share-state','copy-discover','discover-share-state','discover-share-fallback','discover-share-url'):
            self.assertIn(ident,self.doc.ids)
        used=set(re.findall(r"\$\('([a-z][a-z0-9-]*)'\)",self.js))
        self.assertFalse(used-self.doc.ids,used-self.doc.ids)

    def test_accessibility_and_mobile(self):
        self.assertIn('href="#discover"',self.html)
        self.assertIn('aria-live="polite"',self.html)
        self.assertIn('prefers-reduced-motion:reduce',self.css)
        self.assertIn('@media(max-width:580px)',self.css)
        self.assertIn(':focus-visible',self.css)
        self.assertIn('role="img"',self.html)
        self.assertIn('<caption>',self.html)
        self.assertGreaterEqual(self.doc.label_count,4)
        self.assertIn('<noscript>',self.html)

    def test_latest_accepted_subject_jump_links(self):
        # Native anchors must work with JavaScript disabled and preserve the
        # five independently observed EN/RU subject rows and comparison routes.
        block = re.search(
            r'<details id="m1-subject-quicklinks"[^>]*>(.*?)</details>',
            self.html, re.S,
        )
        self.assertIsNotNone(block)
        html = block.group(1)
        nav = re.search(
            r'<nav class="m1-subject-jumps" aria-label="Jump to a subject">(.*?)</nav>',
            html, re.S,
        )
        self.assertIsNotNone(nav)
        subjects = ("books", "culture", "games", "science", "sport")
        for title, slug in zip(("Books", "Culture", "Games", "Science", "Sport"), subjects):
            self.assertIn(f'<a href="#m1-subject-{slug}">{title}</a>', nav.group(1))
            self.assertIn(
                f'<h4 id="m1-subject-{slug}" tabindex="-1">{title}</h4>', html
            )
        self.assertEqual(nav.group(1).count("<a "), 5)
        self.assertEqual(html.count('class="m1-subject-pair"'), 5)
        self.assertEqual(html.count('class="m1-subject-item"'), 10)
        self.assertEqual(html.count('class="m1-pair-compare"'), 5)
        self.assertIn(".m1-subject-jumps a:focus-visible", self.css)
        self.assertIn("min-height:44px", self.css)

    def test_first_screen_subject_shortcuts_reveal_existing_accepted_evidence(self):
        """No duplicate metrics or source links; one shortcut per accepted subject."""
        nav = re.search(
            r'<nav class="m1-subject-shortcuts" aria-label="Jump to accepted EN/RU subject evidence">(.*?)</nav>',
            self.html, re.S,
        )
        self.assertIsNotNone(nav)
        for title, slug in zip(("Books", "Culture", "Games", "Science", "Sport"),
                               ("books", "culture", "games", "science", "sport")):
            self.assertEqual(nav.group(1).count(f'<a href="#m1-subject-{slug}">{title}</a>'), 1)
            self.assertEqual(self.html.count(f'id="m1-subject-{slug}"'), 1)
        self.assertEqual(nav.group(1).count('<a '), 5)
        self.assertLess(self.html.index('id="latest-atlas"'), nav.start())
        self.assertEqual(nav.end(), self.html.index('<div class="hero-foot">'))
        self.assertIn('.m1-subject-shortcuts a:focus-visible', self.css)
        self.assertIn('.m1-subject-shortcuts a{', self.css)
        self.assertIn('min-height:44px', self.css)
        self.assertIn('window.addEventListener(\'hashchange\', revealSubjectHash)', self.js)
        self.assertIn('subjectDisclosure.open = true', self.js)

    def test_source_feedback_is_a_single_native_footer_link(self):
        footer = re.search(r'<footer>.*?</footer>', self.html, re.S)
        self.assertIsNotNone(footer)
        self.assertEqual(self.html.count('id="source-feedback"'), 1)
        self.assertIn(
            '<a href="../evidence/d02-20261018/provenance.json">Provenance ↗</a>'
            '<a id="source-feedback" href="https://github.com/drevendev/Dayflare">Source and feedback on GitHub</a>', footer.group()
        )
        self.assertIn(('a', {'id': 'source-feedback',
                            'href': 'https://github.com/drevendev/Dayflare'}), self.doc.tags)

    def test_external_fetch_and_libraries_are_not_added(self):
        self.assertIn("const ZIP_URL = '../evidence/d02-20261018/source.zip';",self.js)
        self.assertNotIn('http://',self.js.replace('http://www.w3.org/2000/svg',''))
        self.assertNotIn('fetch("https://',self.js)
        self.assertNotIn("document.cookie",self.js)
        self.assertNotIn('localStorage',self.js)
        self.assertNotIn('<iframe',self.html)
        self.assertEqual([d.get('src') for t,d in self.doc.tags if t=='script'],['app.js'])

    def test_expected_real_capsule_has_exact_archive_and_members(self):
        p=ROOT/'evidence/d02-20261018/source.zip'
        raw=p.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),'3fe9070340da79f93b96f8bba1b60d809bc0e8b948a042039af87fb50955d631')
        with zipfile.ZipFile(p) as z:
            self.assertEqual(z.namelist(),['sample.json','receipt.json'])
            sample=json.loads(z.read('sample.json'))
            receipt=json.loads(z.read('receipt.json'))
        self.assertTrue(receipt['success'])
        self.assertEqual(receipt['method_version'],'v0-empirical-35d')
        self.assertEqual(len(sample),6)
        self.assertEqual(sum(len(s['items']) for s in sample),210)

    def test_share_is_version_bound_and_no_title_stitching(self):
        for token in ("u.searchParams.set('ds',DATASET)","u.searchParams.set('m',METHOD)",
                      "u.searchParams.set('s',String(primary))","u.searchParams.set('c',String(secondary))",
                      "u.searchParams.set('ed',series[primary].edition)",
                      "primary=overviewOnly?null:selected", "secondary=overviewOnly?null:compared",
                      "if(primary!==null)", "if(secondary!==null)",
                      "u.hash=primary===null?'#discover'"):
            self.assertIn(token,self.js)
        # An overview link cannot fabricate a selected detail or comparison.
        self.assertIn("const url=viewUrl(true)",self.js)
        self.assertIn("copyExactLink(url,'discover-share-state'",self.js)
        self.assertIn("u.searchParams.set('w','20260811-20260914')",self.js)
        self.assertIn('no cross-edition identity equivalence is assumed',self.js.lower())
        self.assertIn('No measured data is displayed.',self.js)
        # Discovery counts are computed only from validated, visible series.
        for fragment in ("rows.filter(s=>s.edition==='en.wikipedia.org')",
                         "rows.filter(s=>s.edition==='ru.wikipedia.org')",
                         "rows.filter(s=>s.delta>0)",
                         "rows.filter(s=>s.delta<0)",
                         "rows.length-increase-decrease",
                         "No matches in this six-series sample",
                         "historical, not live or Wikipedia-wide"):
            self.assertIn(fragment,self.js)

if __name__=='__main__': unittest.main()
