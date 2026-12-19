"""Serve the exact candidate over real localhost HTTP; exercise verifier failure controls."""
import contextlib
import copy
import json
import http.server
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from tools.build_static_release import bundle_files, digest
from tools.verify_public_release import (VerificationError, verify, origin,
                                         validate_niche_inventory, V2_MANIFEST_SHA256,
                                         V2_ROUTE, V2_SHA256, V2_RECEIPT,
                                         LATEST_MANIFEST_SHA256, LATEST_ROUTE_PINS,
                                         LATEST_ATLAS, LATEST_DIAGNOSTIC,
                                         NOV29_MANIFEST_SHA256, NOV29_ROUTE,
                                         NOV29_SHA256, NOV29_RECEIPT,
                                         COMPACT_MANIFEST_SHA256, COMPACT_CSS_SHA256,
                                         COMPACT_ROOT_SHA256,
                                         EDITION_SHARE_MANIFEST_SHA256, EDITION_SHARE_ROUTE,
                                         EDITION_SHARE_SHA256, EDITION_SHARE_RECEIPT,
                                         EDITION_SHARE_ROOT_SHA256, EDITION_SHARE_CSS_SHA256,
                                         SIGNAL_MANIFEST_SHA256, SIGNAL_ROUTE, SIGNAL_SHA256,
                                         SIGNAL_ROOT_SHA256, SIGNAL_CSS_SHA256, SIGNAL_RECEIPT,
                                         DEC1_WEEKDAY_MANIFEST_SHA256, DEC1_WEEKDAY_ROUTE,
                                         DEC1_WEEKDAY_SHA256, DEC1_WEEKDAY_ROOT_SHA256,
                                         DEC1_WEEKDAY_CSS_SHA256, DEC1_WEEKDAY_RECEIPT,
                                         DEC03_MANIFEST_SHA256, DEC03_ROUTE, DEC03_SHA256,
                                         DEC03_ROOT_SHA256, DEC03_CSS_SHA256, DEC03_RECEIPT,
                                         DEC03_WEEKDAY_MANIFEST_SHA256, DEC03_WEEKDAY_ROUTE, DEC03_WEEKDAY_SHA256,
                                         DEC03_WEEKDAY_ROOT_SHA256, DEC03_WEEKDAY_CSS_SHA256, DEC03_WEEKDAY_RECEIPT,
                                         WEEKDAY_CSV_MANIFEST_SHA256, WEEKDAY_CSV_ROOT_SHA256,
                                         WEEKDAY_CSV_RECEIPT, WEEKDAY_CSV_PINS, _type,
                                         ONE_REQUEST_MANIFEST_SHA256, ONE_REQUEST_ROOT_SHA256,
                                         ONE_REQUEST_RECEIPT, ONE_REQUEST_ROUTE, ONE_REQUEST_SHA256,
                                         DEC14_NAV_MANIFEST_SHA256, DEC14_NAV_ROOT_SHA256, DEC14_NAV_CSS_SHA256,
                                         NOV23_WEEKDAY_MANIFEST_SHA256, NOV23_WEEKDAY_ROOT_SHA256,
                                         NOV23_WEEKDAY_CSS_SHA256, NOV23_WEEKDAY_RECEIPT,
                                         NOV23_WEEKDAY_ROUTE, NOV23_WEEKDAY_CSV_ROUTE)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@contextlib.contextmanager
def served(files, *, modified_type=None, redirected=False, root_override=None, root_redirected=False):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / 'Dayflare'
        root.mkdir()
        for name, data in files.items():
            dest = root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)

        class Custom(QuietHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=temp, **kwargs)
            def guess_type(self, path):
                if modified_type and path.endswith(modified_type[0]):
                    return modified_type[1]
                return super().guess_type(path)
            def do_GET(self):
                if self.path == '/Dayflare/' and root_override is not None:
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html; charset=utf-8')
                    self.send_header('Content-Length', str(len(root_override)))
                    self.end_headers()
                    self.wfile.write(root_override)
                    return
                if self.path == '/Dayflare/' and root_redirected:
                    self.send_response(302)
                    self.send_header('Location', '/Dayflare/index.html')
                    self.end_headers()
                    return
                if redirected and self.path.endswith('index.html'):
                    self.send_response(302)
                    self.send_header('Location', 'https://untrusted.example.net/redirect')
                    self.end_headers()
                else:
                    return super().do_GET()

        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Custom)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}/Dayflare/'
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=3)


class PublicReleaseVerifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = bundle_files()
        cls.pin = digest(cls.files['release-manifest.json'])

    def check_failure(self, files, message, **kwargs):
        with served(files, **kwargs) as url:
            with self.assertRaisesRegex(VerificationError, message):
                verify(url, self.pin, allow_loopback_http=True)

    def test_versioned_inventory_is_exact_and_preserves_old_pin(self):
        # A synthetic manifest-only contract test, not a public receipt.
        old = json.loads(self.files['release-manifest.json'])
        self.assertEqual(validate_niche_inventory(old, self.pin), old['files_sha256'])
        new = copy.deepcopy(old)
        new['files_sha256'][V2_ROUTE] = V2_SHA256
        new['auxiliary_niche_atlas_v2'] = dict(V2_RECEIPT)
        self.assertEqual(len(validate_niche_inventory(new, V2_MANIFEST_SHA256)), 18)
        for invalid, pin in ((new, self.pin), (old, V2_MANIFEST_SHA256)):
            with self.assertRaises(VerificationError):
                validate_niche_inventory(invalid, pin)
        for path in ('old', 'new', 'receipt', 'extra'):
            changed = copy.deepcopy(new)
            if path == 'old':
                changed['auxiliary_niche_atlas']['measured_series'] = 20
            elif path == 'new':
                changed['files_sha256'][V2_ROUTE] = '0' * 64
            elif path == 'receipt':
                changed['auxiliary_niche_atlas_v2']['measured_series'] = 20
            else:
                changed['files_sha256']['unreviewed.html'] = '0' * 64
            with self.assertRaises(VerificationError, msg=path):
                validate_niche_inventory(changed, V2_MANIFEST_SHA256)

    def test_latest_inventory_requires_all_reviewed_routes_and_source_binding(self):
        # Synthetic inventory contract; actual raw manifest and every HTTP body
        # are independently pinned by the public verifier before browser work.
        new = json.loads(self.files['release-manifest.json'])
        new['files_sha256'][V2_ROUTE] = V2_SHA256
        new['auxiliary_niche_atlas_v2'] = dict(V2_RECEIPT)
        new['files_sha256'].update(LATEST_ROUTE_PINS)
        new['auxiliary_additional_nov28'] = {
            'route': LATEST_ATLAS, 'html_sha256': LATEST_ROUTE_PINS[LATEST_ATLAS],
            'daily_observations': 350,
        }
        new['auxiliary_weekday_diagnostic'] = {
            'route': LATEST_DIAGNOSTIC,
            'html_sha256': LATEST_ROUTE_PINS[LATEST_DIAGNOSTIC],
            'atlas_route': LATEST_ATLAS,
            'source_html_sha256': LATEST_ROUTE_PINS[LATEST_ATLAS],
            'observation_window_utc': ['2026-10-25', '2026-11-28'],
            'title_histories': 10, 'daily_observations': 350,
            'median_sensitive': 3, 'adjacent_sensitive': 2,
        }
        self.assertEqual(len(validate_niche_inventory(new, LATEST_MANIFEST_SHA256)), 24)
        for old_pin in (self.pin, V2_MANIFEST_SHA256, '0' * 64):
            with self.assertRaises(VerificationError):
                validate_niche_inventory(new, old_pin)
        for route in LATEST_ROUTE_PINS:
            for missing in (True, False):
                changed = copy.deepcopy(new)
                if missing:
                    del changed['files_sha256'][route]
                else:
                    changed['files_sha256'][route] = '0' * 64
                with self.assertRaises(VerificationError, msg=route):
                    validate_niche_inventory(changed, LATEST_MANIFEST_SHA256)
        for field in ('atlas_route', 'source_html_sha256', 'median_sensitive',
                      'observation_window_utc'):
            changed = copy.deepcopy(new)
            changed['auxiliary_weekday_diagnostic'][field] = 'invalid'
            with self.assertRaisesRegex(VerificationError, 'Nov 28 receipts'):
                validate_niche_inventory(changed, LATEST_MANIFEST_SHA256)
        changed = copy.deepcopy(new)
        changed['files_sha256']['unreviewed.html'] = '0' * 64
        with self.assertRaises(VerificationError):
            validate_niche_inventory(changed, LATEST_MANIFEST_SHA256)

    def test_nov29_inventory_requires_exact_new_receipt_and_preserves_nov28(self):
        # Synthetic inventory, not an HTTPS receipt.
        previous = json.loads(self.files['release-manifest.json'])
        previous['files_sha256'][V2_ROUTE] = V2_SHA256
        previous['auxiliary_niche_atlas_v2'] = dict(V2_RECEIPT)
        previous['files_sha256'].update(LATEST_ROUTE_PINS)
        previous['auxiliary_additional_nov28'] = {
            'route': LATEST_ATLAS, 'html_sha256': LATEST_ROUTE_PINS[LATEST_ATLAS],
            'daily_observations': 350,
        }
        previous['auxiliary_weekday_diagnostic'] = {
            'route': LATEST_DIAGNOSTIC,
            'html_sha256': LATEST_ROUTE_PINS[LATEST_DIAGNOSTIC],
            'atlas_route': LATEST_ATLAS,
            'source_html_sha256': LATEST_ROUTE_PINS[LATEST_ATLAS],
            'observation_window_utc': ['2026-10-25', '2026-11-28'],
            'title_histories': 10, 'daily_observations': 350,
            'median_sensitive': 3, 'adjacent_sensitive': 2,
        }
        self.assertEqual(len(validate_niche_inventory(previous, LATEST_MANIFEST_SHA256)), 24)
        new = copy.deepcopy(previous)
        new['files_sha256'][NOV29_ROUTE] = NOV29_SHA256
        new['auxiliary_additional_nov29'] = copy.deepcopy(NOV29_RECEIPT)
        self.assertEqual(len(validate_niche_inventory(new, NOV29_MANIFEST_SHA256)), 25)
        for invalid, wrong_pin in ((previous, NOV29_MANIFEST_SHA256),
                                   (new, LATEST_MANIFEST_SHA256), (new, '0' * 64)):
            with self.assertRaises(VerificationError):
                validate_niche_inventory(invalid, wrong_pin)
        for field in NOV29_RECEIPT:
            changed = copy.deepcopy(new)
            changed['auxiliary_additional_nov29'][field] = 'invalid'
            with self.subTest(field=field), self.assertRaisesRegex(VerificationError, 'Nov 29 receipt'):
                validate_niche_inventory(changed, NOV29_MANIFEST_SHA256)
        for path in (NOV29_ROUTE, LATEST_ATLAS, LATEST_DIAGNOSTIC, V2_ROUTE):
            changed = copy.deepcopy(new)
            changed['files_sha256'][path] = '0' * 64
            with self.subTest(path=path), self.assertRaises(VerificationError):
                validate_niche_inventory(changed, NOV29_MANIFEST_SHA256)

        # #397 changes no historical inventory entries. The exact new root/CSS
        # pins must be present in addition to the unchanged Nov 29 receipt.
        compact = copy.deepcopy(new)
        compact['files_sha256']['styles.css'] = COMPACT_CSS_SHA256
        compact['files_sha256']['index.html'] = COMPACT_ROOT_SHA256
        self.assertEqual(len(validate_niche_inventory(compact, COMPACT_MANIFEST_SHA256)), 25)
        for path in ('styles.css', 'index.html', NOV29_ROUTE, LATEST_ATLAS, V2_ROUTE):
            changed = copy.deepcopy(compact)
            changed['files_sha256'][path] = '0' * 64
            with self.subTest(compact_path=path), self.assertRaises(VerificationError):
                validate_niche_inventory(changed, COMPACT_MANIFEST_SHA256)
        changed = copy.deepcopy(compact)
        changed['files_sha256']['styles.css'] = '47ba5672a5f4056683c7bdab17ec45e1f3ad3fd6a74762dbb43595f29f7c9e9e'
        with self.assertRaisesRegex(VerificationError, 'compact archive root/CSS pin'):
            validate_niche_inventory(changed, COMPACT_MANIFEST_SHA256)
        changed = copy.deepcopy(compact)
        changed['auxiliary_additional_nov29']['daily_observations'] = 349
        with self.assertRaisesRegex(VerificationError, 'Nov 29 receipt'):
            validate_niche_inventory(changed, COMPACT_MANIFEST_SHA256)
        with self.assertRaises(VerificationError):
            validate_niche_inventory(compact, '0' * 64)

        # #402 adds exactly one immutable report and changes only root/CSS pins.
        edition_share = copy.deepcopy(compact)
        edition_share['files_sha256'].update({
            EDITION_SHARE_ROUTE: EDITION_SHARE_SHA256,
            'styles.css': EDITION_SHARE_CSS_SHA256,
            'index.html': EDITION_SHARE_ROOT_SHA256,
        })
        edition_share['auxiliary_edition_share'] = copy.deepcopy(EDITION_SHARE_RECEIPT)
        self.assertEqual(len(validate_niche_inventory(
            edition_share, EDITION_SHARE_MANIFEST_SHA256)), 26)
        for previous_pin in (self.pin, V2_MANIFEST_SHA256, LATEST_MANIFEST_SHA256,
                             NOV29_MANIFEST_SHA256, COMPACT_MANIFEST_SHA256, '0' * 64):
            with self.subTest(previous_pin=previous_pin), self.assertRaises(VerificationError):
                validate_niche_inventory(edition_share, previous_pin)
        with self.assertRaises(VerificationError):
            validate_niche_inventory(compact, EDITION_SHARE_MANIFEST_SHA256)
        for path in (EDITION_SHARE_ROUTE, 'styles.css', 'index.html', NOV29_ROUTE,
                     LATEST_ATLAS, V2_ROUTE):
            for missing in (True, False):
                changed = copy.deepcopy(edition_share)
                if missing:
                    del changed['files_sha256'][path]
                else:
                    changed['files_sha256'][path] = '0' * 64
                with self.subTest(path=path, missing=missing), self.assertRaises(VerificationError):
                    validate_niche_inventory(changed, EDITION_SHARE_MANIFEST_SHA256)
        for field in EDITION_SHARE_RECEIPT:
            changed = copy.deepcopy(edition_share)
            changed['auxiliary_edition_share'][field] = 'invalid'
            with self.subTest(field=field), self.assertRaisesRegex(
                    VerificationError, 'edition-share release pin'):
                validate_niche_inventory(changed, EDITION_SHARE_MANIFEST_SHA256)
        changed = copy.deepcopy(compact)
        changed['auxiliary_edition_share'] = copy.deepcopy(EDITION_SHARE_RECEIPT)
        with self.assertRaisesRegex(VerificationError, 'Unexpected edition-share receipt'):
            validate_niche_inventory(changed, COMPACT_MANIFEST_SHA256)
        changed = copy.deepcopy(edition_share)
        changed['files_sha256']['unreviewed.html'] = '0' * 64
        with self.assertRaises(VerificationError):
            validate_niche_inventory(changed, EDITION_SHARE_MANIFEST_SHA256)

        # #406 adds one specialist reader, preserving all historical routes.
        signal = copy.deepcopy(edition_share)
        signal['files_sha256'].update({SIGNAL_ROUTE: SIGNAL_SHA256,
                                      'styles.css': SIGNAL_CSS_SHA256,
                                      'index.html': SIGNAL_ROOT_SHA256})
        signal['auxiliary_signal_atlas'] = copy.deepcopy(SIGNAL_RECEIPT)
        self.assertEqual(len(validate_niche_inventory(signal, SIGNAL_MANIFEST_SHA256)), 27)
        for previous_pin in (self.pin, V2_MANIFEST_SHA256, LATEST_MANIFEST_SHA256,
                             NOV29_MANIFEST_SHA256, COMPACT_MANIFEST_SHA256,
                             EDITION_SHARE_MANIFEST_SHA256, '0' * 64):
            with self.subTest(previous_pin=previous_pin), self.assertRaises(VerificationError):
                validate_niche_inventory(signal, previous_pin)
        with self.assertRaises(VerificationError):
            validate_niche_inventory(edition_share, SIGNAL_MANIFEST_SHA256)
        for path in (SIGNAL_ROUTE, 'styles.css', 'index.html', EDITION_SHARE_ROUTE,
                     NOV29_ROUTE, LATEST_ATLAS, V2_ROUTE):
            for missing in (True, False):
                changed = copy.deepcopy(signal)
                if missing:
                    del changed['files_sha256'][path]
                else:
                    changed['files_sha256'][path] = '0' * 64
                with self.subTest(path=path, missing=missing), self.assertRaises(VerificationError):
                    validate_niche_inventory(changed, SIGNAL_MANIFEST_SHA256)
        for field in SIGNAL_RECEIPT:
            changed = copy.deepcopy(signal)
            changed['auxiliary_signal_atlas'][field] = 'invalid'
            with self.subTest(field=field), self.assertRaisesRegex(
                    VerificationError, 'specialist atlas pin'):
                validate_niche_inventory(changed, SIGNAL_MANIFEST_SHA256)
        changed = copy.deepcopy(edition_share)
        changed['auxiliary_signal_atlas'] = copy.deepcopy(SIGNAL_RECEIPT)
        with self.assertRaisesRegex(VerificationError, 'Unexpected specialist atlas receipt'):
            validate_niche_inventory(changed, EDITION_SHARE_MANIFEST_SHA256)

        # #410 adds exactly one report; older routes and receipts remain pinned.
        dec1 = copy.deepcopy(signal)
        dec1['files_sha256'].update({DEC1_WEEKDAY_ROUTE: DEC1_WEEKDAY_SHA256,
                                    'styles.css': DEC1_WEEKDAY_CSS_SHA256,
                                    'index.html': DEC1_WEEKDAY_ROOT_SHA256})
        dec1['auxiliary_dec1_weekday_diagnostic'] = copy.deepcopy(DEC1_WEEKDAY_RECEIPT)
        self.assertEqual(len(validate_niche_inventory(dec1, DEC1_WEEKDAY_MANIFEST_SHA256)), 28)
        for invalid, wrong_pin in ((dec1, SIGNAL_MANIFEST_SHA256),
                                   (signal, DEC1_WEEKDAY_MANIFEST_SHA256),
                                   (dec1, '0' * 64)):
            with self.assertRaises(VerificationError):
                validate_niche_inventory(invalid, wrong_pin)
        for path in (DEC1_WEEKDAY_ROUTE, SIGNAL_ROUTE, 'index.html', 'styles.css',
                     LATEST_DIAGNOSTIC, EDITION_SHARE_ROUTE):
            for missing in (True, False):
                changed = copy.deepcopy(dec1)
                if missing:
                    del changed['files_sha256'][path]
                else:
                    changed['files_sha256'][path] = '0' * 64
                with self.subTest(path=path, missing=missing), self.assertRaises(VerificationError):
                    validate_niche_inventory(changed, DEC1_WEEKDAY_MANIFEST_SHA256)
        for field in DEC1_WEEKDAY_RECEIPT:
            changed = copy.deepcopy(dec1)
            changed['auxiliary_dec1_weekday_diagnostic'][field] = 'invalid'
            with self.subTest(field=field), self.assertRaisesRegex(
                    VerificationError, 'Dec 1 weekday diagnostic pin'):
                validate_niche_inventory(changed, DEC1_WEEKDAY_MANIFEST_SHA256)
        changed = copy.deepcopy(signal)
        changed['auxiliary_dec1_weekday_diagnostic'] = copy.deepcopy(DEC1_WEEKDAY_RECEIPT)
        with self.assertRaisesRegex(VerificationError, 'Unexpected Dec 1 weekday diagnostic receipt'):
            validate_niche_inventory(changed, SIGNAL_MANIFEST_SHA256)

        # #426 adds the same-cohort refresh, without replacing the specialist selection.
        dec03 = copy.deepcopy(dec1)
        dec03['files_sha256'].update({DEC03_ROUTE: DEC03_SHA256,
                                     'styles.css': DEC03_CSS_SHA256,
                                     'index.html': DEC03_ROOT_SHA256})
        dec03['auxiliary_additional_dec03'] = copy.deepcopy(DEC03_RECEIPT)
        self.assertEqual(len(validate_niche_inventory(dec03, DEC03_MANIFEST_SHA256)), 29)
        for invalid, wrong_pin in ((dec03, DEC1_WEEKDAY_MANIFEST_SHA256),
                                   (dec1, DEC03_MANIFEST_SHA256), (dec03, '0' * 64)):
            with self.assertRaises(VerificationError):
                validate_niche_inventory(invalid, wrong_pin)
        for path in (DEC03_ROUTE, DEC1_WEEKDAY_ROUTE, SIGNAL_ROUTE, 'index.html', 'styles.css',
                     LATEST_DIAGNOSTIC, EDITION_SHARE_ROUTE):
            for missing in (True, False):
                changed = copy.deepcopy(dec03)
                if missing:
                    del changed['files_sha256'][path]
                else:
                    changed['files_sha256'][path] = '0' * 64
                with self.subTest(path=path, missing=missing), self.assertRaises(VerificationError):
                    validate_niche_inventory(changed, DEC03_MANIFEST_SHA256)
        for field in DEC03_RECEIPT:
            changed = copy.deepcopy(dec03)
            changed['auxiliary_additional_dec03'][field] = 'invalid'
            with self.subTest(field=field), self.assertRaisesRegex(VerificationError, 'Dec 3 atlas pin'):
                validate_niche_inventory(changed, DEC03_MANIFEST_SHA256)
        changed = copy.deepcopy(dec1)
        changed['auxiliary_additional_dec03'] = copy.deepcopy(DEC03_RECEIPT)
        with self.assertRaisesRegex(VerificationError, 'Unexpected Dec 3 atlas receipt'):
            validate_niche_inventory(changed, DEC1_WEEKDAY_MANIFEST_SHA256)

        # #432 appends a diagnostic without rewriting any dated reader.
        weekday = copy.deepcopy(dec03)
        weekday['files_sha256'].update({DEC03_WEEKDAY_ROUTE: DEC03_WEEKDAY_SHA256,
                                       'index.html': DEC03_WEEKDAY_ROOT_SHA256,
                                       'styles.css': DEC03_WEEKDAY_CSS_SHA256})
        weekday['auxiliary_dec03_weekday_diagnostic'] = copy.deepcopy(DEC03_WEEKDAY_RECEIPT)
        self.assertEqual(len(validate_niche_inventory(weekday, DEC03_WEEKDAY_MANIFEST_SHA256)), 30)
        for invalid, wrong_pin in ((weekday, DEC03_MANIFEST_SHA256),
                                   (dec03, DEC03_WEEKDAY_MANIFEST_SHA256), (weekday, '0' * 64)):
            with self.assertRaises(VerificationError):
                validate_niche_inventory(invalid, wrong_pin)
        for path in (DEC03_WEEKDAY_ROUTE, DEC03_ROUTE, DEC1_WEEKDAY_ROUTE,
                     'index.html', 'styles.css'):
            for missing in (True, False):
                changed = copy.deepcopy(weekday)
                if missing:
                    del changed['files_sha256'][path]
                else:
                    changed['files_sha256'][path] = '0' * 64
                with self.subTest(path=path, missing=missing), self.assertRaises(VerificationError):
                    validate_niche_inventory(changed, DEC03_WEEKDAY_MANIFEST_SHA256)
        for field in DEC03_WEEKDAY_RECEIPT:
            changed = copy.deepcopy(weekday)
            changed['auxiliary_dec03_weekday_diagnostic'][field] = 'invalid'
            with self.subTest(field=field), self.assertRaisesRegex(VerificationError, 'Dec 3 weekday diagnostic pin'):
                validate_niche_inventory(changed, DEC03_WEEKDAY_MANIFEST_SHA256)
        changed = copy.deepcopy(dec03)
        changed['auxiliary_dec03_weekday_diagnostic'] = copy.deepcopy(DEC03_WEEKDAY_RECEIPT)
        with self.assertRaisesRegex(VerificationError, 'Unexpected Dec 3 weekday diagnostic receipt'):
            validate_niche_inventory(changed, DEC03_MANIFEST_SHA256)

        # #437 adds only three pinned downloads and a new landing hash.
        published = copy.deepcopy(weekday)
        published['files_sha256'].update(WEEKDAY_CSV_PINS)
        published['files_sha256']['index.html'] = WEEKDAY_CSV_ROOT_SHA256
        published['auxiliary_weekday_csv_exports'] = copy.deepcopy(WEEKDAY_CSV_RECEIPT)
        self.assertEqual(len(validate_niche_inventory(published, WEEKDAY_CSV_MANIFEST_SHA256)), 33)
        for invalid, wrong_pin in ((published, DEC03_WEEKDAY_MANIFEST_SHA256),
                                   (weekday, WEEKDAY_CSV_MANIFEST_SHA256), (published, '0' * 64)):
            with self.assertRaises(VerificationError):
                validate_niche_inventory(invalid, wrong_pin)
        for path in (*WEEKDAY_CSV_PINS, 'index.html', 'styles.css', DEC03_ROUTE, DEC03_WEEKDAY_ROUTE):
            for missing in (True, False):
                changed = copy.deepcopy(published)
                if missing:
                    del changed['files_sha256'][path]
                else:
                    changed['files_sha256'][path] = '0' * 64
                with self.subTest(path=path, missing=missing), self.assertRaises(VerificationError):
                    validate_niche_inventory(changed, WEEKDAY_CSV_MANIFEST_SHA256)
        for index in range(3):
            for field in WEEKDAY_CSV_RECEIPT['panels'][index]:
                changed = copy.deepcopy(published)
                changed['auxiliary_weekday_csv_exports']['panels'][index][field] = 'invalid'
                with self.subTest(index=index, field=field), self.assertRaises(VerificationError):
                    validate_niche_inventory(changed, WEEKDAY_CSV_MANIFEST_SHA256)
        changed = copy.deepcopy(weekday)
        changed['auxiliary_weekday_csv_exports'] = copy.deepcopy(WEEKDAY_CSV_RECEIPT)
        with self.assertRaisesRegex(VerificationError, 'Unexpected weekday CSV receipt'):
            validate_niche_inventory(changed, DEC03_WEEKDAY_MANIFEST_SHA256)

        # #441 adds exactly one CSV and changes only the landing hash.
        one = copy.deepcopy(published)
        one['files_sha256'][ONE_REQUEST_ROUTE] = ONE_REQUEST_SHA256
        one['files_sha256']['index.html'] = ONE_REQUEST_ROOT_SHA256
        one['auxiliary_one_request_csv_export'] = copy.deepcopy(ONE_REQUEST_RECEIPT)
        self.assertEqual(len(validate_niche_inventory(one, ONE_REQUEST_MANIFEST_SHA256)), 34)
        for invalid, wrong_pin in ((one, WEEKDAY_CSV_MANIFEST_SHA256),
                                   (published, ONE_REQUEST_MANIFEST_SHA256), (one, '0' * 64)):
            with self.assertRaises(VerificationError):
                validate_niche_inventory(invalid, wrong_pin)
        for path in (ONE_REQUEST_ROUTE, SIGNAL_ROUTE, 'index.html', *WEEKDAY_CSV_PINS):
            for missing in (True, False):
                changed = copy.deepcopy(one)
                if missing:
                    del changed['files_sha256'][path]
                else:
                    changed['files_sha256'][path] = '0' * 64
                with self.subTest(path=path, missing=missing), self.assertRaises(VerificationError):
                    validate_niche_inventory(changed, ONE_REQUEST_MANIFEST_SHA256)
        for field in ONE_REQUEST_RECEIPT:
            changed = copy.deepcopy(one)
            changed['auxiliary_one_request_csv_export'][field] = 'invalid'
            with self.subTest(field=field), self.assertRaises(VerificationError):
                validate_niche_inventory(changed, ONE_REQUEST_MANIFEST_SHA256)
        changed = copy.deepcopy(published)
        changed['auxiliary_one_request_csv_export'] = copy.deepcopy(ONE_REQUEST_RECEIPT)
        with self.assertRaisesRegex(VerificationError, 'Unexpected one-request CSV receipt'):
            validate_niche_inventory(changed, WEEKDAY_CSV_MANIFEST_SHA256)

        # #460 retains all previous immutable paths and adds two Nov 23 outputs.
        niche = copy.deepcopy(one)
        niche['files_sha256'].update({
            NOV23_WEEKDAY_ROUTE: NOV23_WEEKDAY_RECEIPT['html_sha256'],
            NOV23_WEEKDAY_CSV_ROUTE: NOV23_WEEKDAY_RECEIPT['csv_sha256'],
            'index.html': NOV23_WEEKDAY_ROOT_SHA256,
            'styles.css': NOV23_WEEKDAY_CSS_SHA256,
        })
        niche['auxiliary_nov23_weekday_diagnostic'] = copy.deepcopy(NOV23_WEEKDAY_RECEIPT)
        self.assertEqual(len(validate_niche_inventory(niche, NOV23_WEEKDAY_MANIFEST_SHA256)), 36)
        for invalid, wrong_pin in ((niche, ONE_REQUEST_MANIFEST_SHA256),
                                   (one, NOV23_WEEKDAY_MANIFEST_SHA256), (niche, '0' * 64)):
            with self.assertRaises(VerificationError):
                validate_niche_inventory(invalid, wrong_pin)
        for path in (NOV23_WEEKDAY_ROUTE, NOV23_WEEKDAY_CSV_ROUTE, 'index.html', 'styles.css',
                     NOV23_WEEKDAY_RECEIPT['atlas_route'], ONE_REQUEST_ROUTE, *WEEKDAY_CSV_PINS):
            for missing in (True, False):
                changed = copy.deepcopy(niche)
                if missing:
                    del changed['files_sha256'][path]
                else:
                    changed['files_sha256'][path] = '0' * 64
                with self.subTest(path=path, missing=missing), self.assertRaises(VerificationError):
                    validate_niche_inventory(changed, NOV23_WEEKDAY_MANIFEST_SHA256)
        for field in NOV23_WEEKDAY_RECEIPT:
            changed = copy.deepcopy(niche)
            changed['auxiliary_nov23_weekday_diagnostic'][field] = 'invalid'
            with self.subTest(field=field), self.assertRaises(VerificationError):
                validate_niche_inventory(changed, NOV23_WEEKDAY_MANIFEST_SHA256)
        changed = copy.deepcopy(one)
        changed['auxiliary_nov23_weekday_diagnostic'] = copy.deepcopy(NOV23_WEEKDAY_RECEIPT)
        with self.assertRaisesRegex(VerificationError, 'Unexpected Nov 23 weekday diagnostic receipt'):
            validate_niche_inventory(changed, ONE_REQUEST_MANIFEST_SHA256)

        # #517 only changes the landing and stylesheet, not historical readers.
        current = copy.deepcopy(niche)
        current['files_sha256'].update({'index.html': DEC14_NAV_ROOT_SHA256,
                                        'styles.css': DEC14_NAV_CSS_SHA256})
        self.assertEqual(len(validate_niche_inventory(current, DEC14_NAV_MANIFEST_SHA256)), 36)
        for invalid, wrong_pin in ((current, NOV23_WEEKDAY_MANIFEST_SHA256),
                                   (niche, DEC14_NAV_MANIFEST_SHA256), (current, '0' * 64)):
            with self.assertRaises(VerificationError):
                validate_niche_inventory(invalid, wrong_pin)
        for path in ('index.html', 'styles.css', NOV23_WEEKDAY_ROUTE, NOV23_WEEKDAY_CSV_ROUTE):
            changed = copy.deepcopy(current)
            changed['files_sha256'][path] = '0' * 64
            with self.subTest(path=path), self.assertRaises(VerificationError):
                validate_niche_inventory(changed, DEC14_NAV_MANIFEST_SHA256)
        changed = copy.deepcopy(current)
        changed['auxiliary_nov23_weekday_diagnostic']['csv_rows'] = 151
        with self.assertRaises(VerificationError):
            validate_niche_inventory(changed, DEC14_NAV_MANIFEST_SHA256)

    def test_weekday_csv_content_type(self):
        for mime in ('text/csv; charset=utf-8', 'application/csv', 'application/octet-stream'):
            _type('weekday.csv', mime)
        for mime in ('text/html', 'application/json', 'text/csv; charset=latin-1', ''):
            with self.subTest(mime=mime), self.assertRaises(VerificationError):
                _type('weekday.csv', mime)

    def test_exact_candidate_and_subdirectory(self):
        with served(self.files) as url:
            outcome = verify(url, self.pin, allow_loopback_http=True)
        self.assertEqual(outcome.verified_assets, 16)
        self.assertEqual(outcome.dataset_id, 'd02-20261018-084126')
        self.assertEqual(outcome.status, 'HTTP_BYTES_VERIFIED_NOT_BROWSER_VERIFIED')
        self.assertEqual(outcome.transport, 'local-loopback-http')

    def test_visitor_root_must_match_explicit_index(self):
        # A host can serve the exact approved /index.html while the actual
        # user-facing project root points to stale, unreviewed HTML.
        with served(self.files, root_override=b'<!doctype html><title>Stale landing</title>') as url:
            with self.assertRaisesRegex(VerificationError, 'Visitor root HTML differs'):
                verify(url, self.pin, allow_loopback_http=True)

    def test_visitor_root_redirect_is_not_proof_of_served_bytes(self):
        with served(self.files, root_redirected=True) as url:
            with self.assertRaisesRegex(VerificationError, 'Redirect not accepted'):
                verify(url, self.pin, allow_loopback_http=True)

    def test_dated_niche_reader_requires_exact_http_bytes_and_html_type(self):
        from tools.build_static_release import NICHE_ROUTE
        changed = dict(self.files)
        changed[NICHE_ROUTE] += b' '
        self.check_failure(changed, NICHE_ROUTE + ': served bytes differ')
        del changed[NICHE_ROUTE]
        self.check_failure(changed, NICHE_ROUTE + ': HTTP request failed')
        self.check_failure(self.files, 'Incorrect Content-Type',
                           modified_type=(NICHE_ROUTE, 'text/plain'))

    def test_ambiguous_manifest_fails_before_asset_fetch_even_with_matching_pin(self):
        manifest = json.loads(self.files['release-manifest.json'])
        raw = json.dumps(manifest, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
        cases = [
            (b'{"dataset_id":"wrong",' + raw[1:], 'Duplicate release manifest field'),
            (b'{"dataset_id":' + json.dumps(manifest['dataset_id']).encode() + b',' + raw[1:],
             'Duplicate release manifest field'),
            (br'{"\u0064ataset_id":"wrong",' + raw[1:], 'Duplicate release manifest field'),
            (raw.replace(b'"files_sha256":{', b'"files_sha256":{"index.html":"wrong",', 1),
             'Duplicate release manifest field'),
            *((b'{"extra":' + token + b',' + raw[1:], 'Non-finite release manifest constant')
              for token in (b'NaN', b'Infinity', b'-Infinity')),
            *((raw.decode('utf-8').encode(encoding), 'Invalid release manifest JSON')
              for encoding in ('utf-16', 'utf-32')),
            (b'\xef\xbb\xbf' + raw, 'Invalid release manifest JSON'),
        ]
        for malformed, message in cases:
            with self.subTest(message=message, prefix=malformed[:50]):
                self.assertNotEqual(malformed, raw)
                # The independent pin is deliberately correct for the bad bytes.
                # Only transport is mocked; all actual verifier gates remain.
                with patch('tools.verify_public_release._fetch', return_value=malformed) as fetch:
                    with self.assertRaisesRegex(VerificationError, message):
                        verify('https://drevendev.github.io/Dayflare/', digest(malformed))
                    self.assertEqual(fetch.call_count, 1)
                    self.assertEqual(fetch.call_args.args[1:3],
                                     ('https://drevendev.github.io/Dayflare/release-manifest.json',
                                      'release-manifest.json'))

    def test_valid_utf8_manifest_reformatting_preserves_verification(self):
        # The original M0 fixture admits its own independent pin, unlike the
        # exact historical expanded-inventory allowlist.
        files = dict(self.files)
        manifest = json.loads(files['release-manifest.json'])
        reformatted = json.dumps(manifest, ensure_ascii=False, indent=2,
                                 sort_keys=False).encode('utf-8') + b'\n'
        files['release-manifest.json'] = reformatted
        with served(files) as url:
            outcome = verify(url, digest(reformatted), allow_loopback_http=True)
        self.assertEqual(outcome.verified_assets, 16)
        self.assertEqual(outcome.status, 'HTTP_BYTES_VERIFIED_NOT_BROWSER_VERIFIED')

    def test_wrong_or_stale_manifest_pin(self):
        with served(self.files) as url:
            with self.assertRaisesRegex(VerificationError, 'Served manifest differs'):
                verify(url, '0' * 64, allow_loopback_http=True)

    def test_tampered_javascript_does_not_pass(self):
        altered = dict(self.files)
        altered['app.js'] += b'// changed after build\n'
        self.check_failure(altered, 'app.js: served bytes differ')

    def test_identity_explorer_javascript_tampering_is_not_a_valid_release(self):
        altered = dict(self.files)
        altered['identity-explorer.js'] += b'// tampered after acceptance\n'
        self.check_failure(altered, 'identity-explorer.js: served bytes differ')

    def test_curated_search_script_missing_or_mutated_is_rejected(self):
        changed = dict(self.files)
        changed['curated-explorer.js'] += b'// tampered after acceptance\n'
        self.check_failure(changed, 'curated-explorer.js: served bytes differ')
        changed = dict(self.files)
        del changed['curated-explorer.js']
        self.check_failure(changed, 'curated-explorer.js: HTTP request failed')

    def test_identity_source_tampering_is_not_a_valid_release(self):
        altered=dict(self.files)
        altered['identities-m1-20261024.json']+=b' '
        self.check_failure(altered,'identities-m1-20261024.json: served bytes differ')
        altered=dict(self.files)
        del altered['identities-m1-20261024.html']
        self.check_failure(altered,'identities-m1-20261024.html: HTTP request failed')

    def test_cross_subject_history_and_html_tampering_is_not_valid_release(self):
        altered = dict(self.files)
        altered['m1-cross-subject-20261025.json'] += b' '
        self.check_failure(altered, 'm1-cross-subject-20261025.json: served bytes differ')
        altered = dict(self.files)
        altered['m1-cross-subject-20261025.html'] = altered['m1-cross-subject-20261025.html'].replace(
            b'>17,239<', b'>17,999<')
        self.assertNotEqual(altered['m1-cross-subject-20261025.html'],
                            self.files['m1-cross-subject-20261025.html'])
        self.check_failure(altered, 'm1-cross-subject-20261025.html: served bytes differ')

    def test_curated_20_series_tamper_or_missing_assets_are_rejected(self):
        changed = dict(self.files)
        changed['m1-curated-20261023.json'] += b' '
        self.check_failure(changed, 'm1-curated-20261023.json: served bytes differ')
        changed = dict(self.files)
        changed['m1-curated-20261023.html'] += b'<!-- unauthorized -->'
        self.check_failure(changed, 'm1-curated-20261023.html: served bytes differ')
        changed = dict(self.files)
        del changed['m1-curated-20261023.html']
        self.check_failure(changed, 'm1-curated-20261023.html: HTTP request failed')

    def test_missing_history_is_not_zero_or_success(self):
        altered = dict(self.files)
        del altered['evidence/d02-20261018/source.zip']
        self.check_failure(altered, 'source.zip: HTTP request failed')

    def test_wrong_content_type(self):
        self.check_failure(self.files, 'Incorrect Content-Type',
                           modified_type=('.js','text/html'))

    def test_external_redirect_not_followed(self):
        self.check_failure(self.files, 'Redirect not accepted', redirected=True)

    def test_public_http_and_ambiguous_roots_rejected(self):
        with self.assertRaisesRegex(VerificationError, 'HTTPS required'):
            origin('http://example.org/Dayflare/', allow_loopback_http=True)
        with self.assertRaisesRegex(VerificationError, 'HTTPS required'):
            origin('http://localhost/Dayflare/', allow_loopback_http=True)
        with self.assertRaisesRegex(VerificationError, 'trailing-slash'):
            origin('https://example.org/Dayflare/../other/')
        with self.assertRaisesRegex(VerificationError, 'credentials'):
            origin('https://alice:secret@example.org/Dayflare/')


if __name__ == '__main__':
    unittest.main()
