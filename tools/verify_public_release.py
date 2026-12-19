"""Verify the exact HTTP bytes of a reviewed Dayflare static release.

This is a read-only publication check, NOT a deployment step or proof of
browser usability. Pin the approved manifest SHA-256 from the accepted build;
without that independent pin, a self-consistent wrong/stale release passes.

Usage (after authorized deployment):
    python -m tools.verify_public_release \
      --base-url https://drevendev.github.io/Dayflare/ \
      --expected-manifest-sha256 <64-hex-sha256>

For local HTTP-only regression tests, --allow-loopback-http is accepted with a
numeric loopback host; those results must never be labeled LIVE_VERIFIED.
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import re
from dataclasses import dataclass
from urllib.parse import quote, unquote, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

from tools.build_static_release import NICHE_ROUTE, NICHE_SHA256, NICHE_RECEIPT
from tools.m1_cross_subject_static import validate_assets
from tools.m1_curated_static import validate_assets as validate_curated_assets

MAX_MANIFEST_BYTES = 128 * 1024
MAX_ASSET_BYTES = 1024 * 1024
MAX_TOTAL_BYTES = 5 * 1024 * 1024
EXPECTED_DATASET = 'd02-20261018-084126'
EXPECTED_METHOD = 'v0-empirical-35d'
EXPECTED_WINDOW = ['2026-08-11', '2026-09-14']
REQUIRED_ASSETS = {NICHE_ROUTE,
    'index.html', 'app.js', 'styles.css', 'evidence.html',
    'evidence/d02-20261018/source.zip',
    'evidence/d02-20261018/provenance.json',
    'evidence/d02-20261018/README.md', '.nojekyll',
    'identities-m1-20261024.html', 'identities-m1-20261024.json',
    'identity-explorer.js', 'curated-explorer.js',
    'm1-cross-subject-20261025.html', 'm1-cross-subject-20261025.json',
    'm1-curated-20261023.html', 'm1-curated-20261023.json',
}
VISITOR_ASSETS = REQUIRED_ASSETS - {'.nojekyll'}
# Exact #365 native release, not a wildcard admission of future editions.
V2_MANIFEST_SHA256 = '6ed2982d3046682de3f2e95ff54f9f16f2d75e9b353a16b529c13591bee29f62'
V2_ROUTE = 'dayflare-19-2026-11-23-v2.html'
V2_SHA256 = '45b96340b06b9fd07f3351cb47806e259dde7603e88d69e10d3b1ec88299e33b'
V2_RECEIPT = dict(NICHE_RECEIPT, route=V2_ROUTE, html_sha256=V2_SHA256,
                  source_revision='b4ad66e183dc89af63f62f9a68a53220d6e68fcf',
                  provenance_status='runtime_reported_transport_not_independently_authenticated')
# Exact #388 landed root inventory (not a general future-manifest allowance).
LATEST_MANIFEST_SHA256 = 'ca948ecaf1eac71ab462ce88fc5eba00f95e319ed24a9108f2c45855c719a648'
LATEST_ROUTE_PINS = {
    'dayflare-10-2026-11-24.html': 'd10a88e60547cdcd5f7c2dec0068ea0cde12e4b25a7ae6bae6d438406bf4f521',
    'dayflare-10-2026-11-26.html': '9639ead21a8e89fbe9d596323a5cf3e4ff022ebcb7137483b801d76b92ea7733',
    'sensitivity-10-2026-11-24.html': '4e5fa29bc8c9a984ed969d071b2148efc08418be4d9ffe5df19bc0c51bafc627',
    'sensitivity-19-2026-11-23.html': '13ce6f45fcbd0848ea1d24a6376bf6cdefec096e19a630e3721c416a33ff6023',
    'dayflare-10-2026-11-28.html': '179dca0d55b4cdb58cdbd5d3c1f8a01b74f3763889bbad34a3c6f5da0a8e3c63',
    'weekday-10-2026-11-28.html': 'f9a7f4edbd37998298fad28900d031e216eb701c166b0973163ecd7c5426222e',
}
LATEST_ATLAS = 'dayflare-10-2026-11-28.html'
LATEST_DIAGNOSTIC = 'weekday-10-2026-11-28.html'
# Exact #393 deployed tree; retain the earlier #388 admission unchanged.
NOV29_MANIFEST_SHA256 = '9e52fb1f7843baa5b55ff0c05ed8f903f43b8acd1b0d04dd4855e05fd9e51605'
# Exact #397 compact archive: same inventory and historical receipts, new CSS only.
COMPACT_MANIFEST_SHA256 = 'b91b3a69b56819f129ee9b23414a54f4f665c1756594c1c71c89f1e2de3cd3e5'
COMPACT_CSS_SHA256 = 'b1ae3a00d7f42bc149c0c2928da920475523e227c567f53f53e78787909cfa51'
COMPACT_ROOT_SHA256 = 'a02caca7582e75578a9d39680eb5a3ebb21e1de2b30ea11ae73ceb05f336be5c'
# Exact #402 deployed inventory; historical #397 admission remains unchanged.
EDITION_SHARE_MANIFEST_SHA256 = 'b51b0938845455b78e4f38d251ca25df572db70ab0413f6db683748802aafd31'
EDITION_SHARE_ROUTE = 'edition-share-2026-11-29.html'
EDITION_SHARE_SHA256 = '8f3b61e38232623bf9f45f95f24eee26cca0c8620a72083bd28cbe24f9f3bd9b'
EDITION_SHARE_ROOT_SHA256 = '52e7486d9eede4eaa3a6bb67ff88d018e0db8b9f7ea2b8fde55cc76b3b7f18f8'
EDITION_SHARE_CSS_SHA256 = '6aaac5095f4c1a3c764547705e14b5c5b96a54d33915a06a271eafd69f6931cb'
EDITION_SHARE_RECEIPT = {
    "route": "edition-share-2026-11-29.html",
    "html_sha256": "8f3b61e38232623bf9f45f95f24eee26cca0c8620a72083bd28cbe24f9f3bd9b",
    "source_revision": "66f1ad1af28cf372d22c2ec8a52d6f6488b61a39",
    "atlas_route": "dayflare-10-2026-11-29.html",
    "source_html_sha256": "825d716ac7711b61c067fc53a9beeeab659fc10d6d0d3e03dd938d4c792a2a9e",
    "diagnostic_version": "edition-share-weekly-v1",
    "observation_window_utc": [
        "2026-10-26",
        "2026-11-29"
    ],
    "retrieved_utc": "2026-12-03T19:22:50.572361+00:00",
    "title_histories": 2,
    "title_daily_observations": 70,
    "aggregate_daily_observations": 70,
    "source_receipt_sha256": "0c5c8d761613d78103d26e688b439da6f91384cfbee9f2e43e799ed78f9dbf72",
    "report_json_sha256": "5a9806d95c5f9ac6b9138783b6630d78ab390ac3e4568c72e36f1c648349e9a0",
    "evidence_run": 47184291221,
    "source_artifact": 15763702503,
    "browser_artifact": 15764558210,
    "provenance_status": "runtime_reported_transport_not_independently_authenticated"
}
# Exact #406 deployed inventory, preserving all prior admissions.
SIGNAL_MANIFEST_SHA256 = 'd74506ac115fbdc2f187741955447f4c9218b2d6e83ba7b5d163963310a75b09'
SIGNAL_ROUTE = 'dayflare-10-2026-12-01-signal.html'
SIGNAL_SHA256 = '6d93986a15cfed35e3f4e22d0a2903a869e2b4f3d06734d6c884bac16c873ce1'
SIGNAL_ROOT_SHA256 = 'b9f755cae94efed52ee10f72439d0327d9b5813cd46c0026abb9d2b7da1daf42'
SIGNAL_CSS_SHA256 = 'c503f513b01041938d2b8ce7dd82261f25cebdd1f51a79e005e39e64d499cf36'
SIGNAL_RECEIPT = {
    "route": "dayflare-10-2026-12-01-signal.html",
    "html_sha256": "6d93986a15cfed35e3f4e22d0a2903a869e2b4f3d06734d6c884bac16c873ce1",
    "candidate_sha256": "9541891b7f2146affe2e6d72866b68d17fde3f2c165c29f4b037a8e3d6ea7544",
    "candidate_manifest_sha256": "a97b70b0d7947199ec0e48da6190993e12eeafab49d4a99988e11367118873dc",
    "source_revision": "394f2fa22fa5c846ee8f226f178623d7a6af83b8",
    "dataset_id": "run-20261204-052552-d6eff7620d99",
    "method_version": "v0-empirical-35d",
    "observation_window_utc": [
        "2026-10-28",
        "2026-12-01"
    ],
    "retrieved_at": "2026-12-04T05:25:52Z",
    "measured_series": 10,
    "daily_observations": 350,
    "provenance_status": "runtime_reported_transport_not_independently_authenticated"
}
# Exact #410 landed inventory; earlier releases remain independently pinned.
DEC1_WEEKDAY_MANIFEST_SHA256 = '5b428f2a2e65092fa688da544ec4bdee4c1411da24e6e2ae3311e66e3681a548'
DEC1_WEEKDAY_ROUTE = 'weekday-10-2026-12-01-signal.html'
DEC1_WEEKDAY_SHA256 = '7d15d8626026365aef2460524722f1938a9667deb3b45996e8bd2f0213c2ab43'
DEC1_WEEKDAY_ROOT_SHA256 = 'c4ddc2940e794ba76138e2f815ccea4641fbc8c881db2e84e2d443f9362627e9'
DEC1_WEEKDAY_CSS_SHA256 = '143273d4cbd11af641c0856b38164137b32539b8c0a286dd7225bce5c717e409'
DEC1_WEEKDAY_RECEIPT = {
    "route": "weekday-10-2026-12-01-signal.html",
    "html_sha256": "7d15d8626026365aef2460524722f1938a9667deb3b45996e8bd2f0213c2ab43",
    "source_html_sha256": "6d93986a15cfed35e3f4e22d0a2903a869e2b4f3d06734d6c884bac16c873ce1",
    "atlas_route": "dayflare-10-2026-12-01-signal.html",
    "source_revision": "7905ebeb0fc1fa3caae646cd9b8b149e779fd499",
    "diagnostic_version": "matched-weekday-omission-v1",
    "observation_window_utc": [
        "2026-10-28",
        "2026-12-01"
    ],
    "title_histories": 10,
    "daily_observations": 350,
    "median_sensitive": 2,
    "adjacent_sensitive": 5,
    "report_json_sha256": "d9c7cb875120437e79db20986a3852f342e0a1ed21ef1ccd9649437dd681b246",
    "evidence_run": 47417450212,
    "browser_artifact": 15885119275
}
# Exact #426 landed inventory; preserve all prior admissions.
DEC03_MANIFEST_SHA256 = '69c3cf9ba77e0d99f3736a8f2ea3ff50426c219ae5662f01af3da9024f0070e1'
DEC03_ROUTE = 'dayflare-10-2026-12-03.html'
DEC03_SHA256 = '9fd5941e1f2d87fb45be55ecfb0a66038e1db3ba721a721a7c6047747392285c'
DEC03_ROOT_SHA256 = '122dc973ea4cb5dfb944c54f90ccf1b517812b5e8241d7a43196745663af6ade'
DEC03_CSS_SHA256 = 'c609cac7d68186530f0e7b97588f8e126041ea1dd97fb3c0f2a9b33cc754bd33'
DEC03_RECEIPT = {
    "route": "dayflare-10-2026-12-03.html",
    "html_sha256": "9fd5941e1f2d87fb45be55ecfb0a66038e1db3ba721a721a7c6047747392285c",
    "candidate_sha256": "a134455eccaed348dfcef5099d9b44505dd0a3aaea0cf00a837b6cd73b0d4f41",
    "candidate_manifest_sha256": "2ea835721911c9e39740ea1c4ee897930786e81f52f2eee7eb5dad6c5bf3fbb0",
    "source_revision": "aaa9a4dc24392289e8d3b940cc3c7ed16c0c3a57",
    "dataset_id": "run-20261206-152052-817b3ad77382",
    "method_version": "v0-empirical-35d",
    "observation_window_utc": [
        "2026-10-30",
        "2026-12-03"
    ],
    "retrieved_at": "2026-12-06T15:20:52Z",
    "measured_series": 10,
    "daily_observations": 350,
    "provenance_status": "runtime_reported_transport_not_independently_authenticated"
}
# Exact #432 landed inventory; preserve all prior admissions.
DEC03_WEEKDAY_MANIFEST_SHA256 = 'f3877417389c488860706b31c1c9fd1749e2e883d9849e9baf6a18d313220f82'
DEC03_WEEKDAY_ROUTE = 'weekday-10-2026-12-03.html'
DEC03_WEEKDAY_SHA256 = '601203ebd60d3e40a8a47ff9db47c6a338111d4b6bbf4bf672cb026de37cd9ab'
DEC03_WEEKDAY_ROOT_SHA256 = '6516a0d27a900f77072f48918cccbdbce72a51f589977e429c8094d669e549c7'
DEC03_WEEKDAY_CSS_SHA256 = '40ed06921ba399d7065b66c3857bba4b48b273a90bc83434723e854a2550a9da'
DEC03_WEEKDAY_RECEIPT = {
    "route": "weekday-10-2026-12-03.html",
    "html_sha256": "601203ebd60d3e40a8a47ff9db47c6a338111d4b6bbf4bf672cb026de37cd9ab",
    "source_html_sha256": "9fd5941e1f2d87fb45be55ecfb0a66038e1db3ba721a721a7c6047747392285c",
    "atlas_route": "dayflare-10-2026-12-03.html",
    "source_revision": "d8970d657efaf8fc64fcbd4bb75c7d0a627cee1d",
    "diagnostic_version": "matched-weekday-omission-v1",
    "observation_window_utc": [
        "2026-10-30",
        "2026-12-03"
    ],
    "title_histories": 10,
    "daily_observations": 350,
    "median_sensitive": 2,
    "adjacent_sensitive": 1,
    "report_json_sha256": "eb55eb3b70407fefe147740d370428bd7dda24f4d2c7795ac2cd2c0da1ac5330",
    "evidence_run": 47800122394,
    "browser_artifact": 16051366408
}
# Exact #437 native deployment; only the three reviewed CSVs extend #432.
WEEKDAY_CSV_MANIFEST_SHA256 = 'd62eca3f3ffdebbb2cf305c2a9378ed221a57db391f81c6e79d86d4797d548a4'
WEEKDAY_CSV_ROOT_SHA256 = '06301c9125c7908f6e579a5a1bd33cdd139a918a554e600358238f89e7cedd17'
WEEKDAY_CSV_RECEIPT = {
    "source_revision": "1fb4607f1bd78a0067fde70861b6650ce0325985",
    "diagnostic_version": "matched-weekday-omission-v1",
    "panels": [
        {
            "panel": "nov28",
            "route": "weekday-10-2026-11-28.csv",
            "sha256": "66007eae65ba6c0c357ce247172865b3d513830efc6f6e2a241e0e6dfeb59d7f",
            "source_html": "dayflare-10-2026-11-28.html",
            "source_html_sha256": "179dca0d55b4cdb58cdbd5d3c1f8a01b74f3763889bbad34a3c6f5da0a8e3c63",
            "observation_window_utc": [
                "2026-10-25",
                "2026-11-28"
            ],
            "rows": 80
        },
        {
            "panel": "dec1-signal",
            "route": "weekday-10-2026-12-01-signal.csv",
            "sha256": "abe80654c5816323705df5f0c8e0245f27c5251103233527fb9e442f902e4bf8",
            "source_html": "dayflare-10-2026-12-01-signal.html",
            "source_html_sha256": "6d93986a15cfed35e3f4e22d0a2903a869e2b4f3d06734d6c884bac16c873ce1",
            "observation_window_utc": [
                "2026-10-28",
                "2026-12-01"
            ],
            "rows": 80
        },
        {
            "panel": "dec03",
            "route": "weekday-10-2026-12-03.csv",
            "sha256": "a82b6f9e32277ff7a63b2f4b5beece81764edee0d964e8bd3db774e5bd7b9e0e",
            "source_html": "dayflare-10-2026-12-03.html",
            "source_html_sha256": "9fd5941e1f2d87fb45be55ecfb0a66038e1db3ba721a721a7c6047747392285c",
            "observation_window_utc": [
                "2026-10-30",
                "2026-12-03"
            ],
            "rows": 80
        }
    ]
}
WEEKDAY_CSV_PINS = {panel['route']: panel['sha256'] for panel in WEEKDAY_CSV_RECEIPT['panels']}
# Exact #441 deployed inventory; all #437 entries except the landing are unchanged.
ONE_REQUEST_MANIFEST_SHA256 = '25ae69b4a828ccc30e0d9dd02fcf1a35cd72c1ae718e99c696fa45f2054466bc'
ONE_REQUEST_ROOT_SHA256 = '1125f641604722133a518373350d146f845ecb517a55ad7aadd5907728828238'
ONE_REQUEST_RECEIPT = {
    "source_revision": "4a540ef822ef49e50068f3ab712d87486edb9d65",
    "diagnostic_version": "one-request-sensitivity-v1",
    "route": "one-request-10-2026-12-01.csv",
    "sha256": "0c663692cf086c0c85ad97ab6d3cb3d59fa35c3a5cfebbe13e9d028a4512e350",
    "source_html": "dayflare-10-2026-12-01-signal.html",
    "source_html_sha256": "6d93986a15cfed35e3f4e22d0a2903a869e2b4f3d06734d6c884bac16c873ce1",
    "observation_window_utc": [
        "2026-10-28",
        "2026-12-01"
    ],
    "title_histories": 10,
    "daily_observations": 350,
    "observed_rows": 10,
    "hypothetical_rows": 100,
    "rows": 110,
    "columns": 24,
    "evidence_run": 48243365859,
    "source_artifact": 16255831588
}
ONE_REQUEST_ROUTE = ONE_REQUEST_RECEIPT['route']
ONE_REQUEST_SHA256 = ONE_REQUEST_RECEIPT['sha256']
# Exact #460 deployed inventory; historical routes remain byte-identical.
NOV23_WEEKDAY_MANIFEST_SHA256 = 'f622228f0c94731314b105e341962570a9c6f229878d13d07a8ef3a0c45f4666'
NOV23_WEEKDAY_ROOT_SHA256 = '02b80d0c6f3ab4018d8899ebf4c8154089cd4f2a3218b5cd611077cacb9d12a1'
NOV23_WEEKDAY_CSS_SHA256 = '16b650ad84feff375a535fd15ff6a79b7a3c15ab0fee01350f8419c8474e6f4a'
# Exact #517 reviewed landing: same 36 assets and receipts as #460,
# but new root/CSS bytes. Keep the prior historical pin distinct.
DEC14_NAV_MANIFEST_SHA256 = 'be85a642e05bb665f66aec82b6b3e86a28cd939c13797522c4c048613a4f6919'
DEC14_NAV_ROOT_SHA256 = '680279d9346a14bfb35ebaf46765718d5600c8131db952d6c5167a1479cd816c'
DEC14_NAV_CSS_SHA256 = '469f3ead8d2f24eaf912b0e3937bb6b4df6b1c2d7606d8fb35c86df281b9c116'
NOV23_WEEKDAY_RECEIPT = {
    "route": "weekday-19-2026-11-23.html",
    "html_sha256": "e42fe4563f750c8eaa11a4ba2105878467beaa8d59120daa110d26d2d0727520",
    "csv_route": "weekday-19-2026-11-23.csv",
    "csv_sha256": "55406d6aeb399adb6d9b240e55ad519662112028d4bc4b0d1eaf63f52eab514d",
    "source_html_sha256": "8045f27d478ee096adac09db35d35f767b45699aaf009483a206d4d617ef1d64",
    "atlas_route": "dayflare-19-2026-11-23-summary.html",
    "source_revision": "ca71d1c76246142f6ec0febf7c7ce9b8e2e42749",
    "diagnostic_version": "matched-weekday-omission-v1",
    "observation_window_utc": [
        "2026-10-20",
        "2026-11-23"
    ],
    "title_histories": 19,
    "daily_observations": 665,
    "median_sensitive": 5,
    "adjacent_sensitive": 10,
    "csv_rows": 152,
    "report_json_sha256": "ff6c87a796e6c25bb238efbd50b53ea3bde51ce0ae0b75411d9c5d05dee9216e",
    "evidence_run": 48720515947,
    "browser_artifact": 16489048291
}
NOV23_WEEKDAY_ROUTE = NOV23_WEEKDAY_RECEIPT['route']
NOV23_WEEKDAY_CSV_ROUTE = NOV23_WEEKDAY_RECEIPT['csv_route']
NOV29_ROUTE = 'dayflare-10-2026-11-29.html'
NOV29_SHA256 = '825d716ac7711b61c067fc53a9beeeab659fc10d6d0d3e03dd938d4c792a2a9e'
NOV29_RECEIPT = {
    "route": "dayflare-10-2026-11-29.html",
    "html_sha256": "825d716ac7711b61c067fc53a9beeeab659fc10d6d0d3e03dd938d4c792a2a9e",
    "candidate_sha256": "ec37370cd844033d6299fa72de1422886bec6234327412b280addacf1961a49c",
    "candidate_manifest_sha256": "f109c8a2edc1d539a9d04ec09be8ea6f9084dbc26916d5787058c7d179ccd115",
    "source_revision": "315bc7ca4049b21388b8c3c99804244c5f83769b",
    "dataset_id": "run-20261202-142641-08edd1da53a4",
    "method_version": "v0-empirical-35d",
    "observation_window_utc": [
        "2026-10-26",
        "2026-11-29"
    ],
    "retrieved_at": "2026-12-02T14:26:41Z",
    "measured_series": 10,
    "daily_observations": 350,
    "provenance_status": "runtime_reported_transport_not_independently_authenticated"
}
MIME = {
    '.html': {'text/html'},
    '.js': {'text/javascript', 'application/javascript', 'application/x-javascript'},
    '.css': {'text/css'},
    '.json': {'application/json', 'text/json'},
    '.zip': {'application/zip', 'application/x-zip-compressed', 'application/octet-stream'},
    '.csv': {'text/csv', 'application/csv', 'application/octet-stream'},
    '.md': {'text/plain', 'text/markdown', 'text/x-markdown', 'application/octet-stream'},
}


class VerificationError(ValueError):
    """A served byte, type or version is inconsistent with the pinned release."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise VerificationError(f'Redirect not accepted at {req.full_url}: HTTP {code}')


def hexdigest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def origin(base_url: str, *, allow_loopback_http: bool = False) -> bool:
    """Validate an explicit static site root. Returns True for HTTPS."""
    p = urlsplit(base_url)
    if p.username or p.password or p.query or p.fragment or not p.hostname:
        raise VerificationError('Base URL must have a host, no credentials/query/fragment')
    if not p.path.endswith('/') or '\\' in p.path or any(
        v in ('.', '..') for v in unquote(p.path).split('/')
    ):
        raise VerificationError('Base URL must point to a clean trailing-slash directory')
    if p.scheme == 'https':
        return True
    if p.scheme == 'http' and allow_loopback_http:
        try:
            if ipaddress.ip_address(p.hostname).is_loopback:
                return False
        except ValueError:
            pass
    raise VerificationError('HTTPS required (except explicit numeric loopback testing)')


def _path(name: str) -> None:
    if (not isinstance(name, str) or len(name) > 180 or not name or name.startswith('/')
            or '\\' in name or '%' in name or '?' in name or '#' in name
            or any(p in ('', '.', '..') for p in name.split('/'))):
        raise VerificationError(f'Unsafe release path: {name!r}')


def _type(name: str, header: str) -> None:
    ext = '.' + name.rsplit('.', 1)[-1]
    mime = header.split(';', 1)[0].strip().lower()
    if ext not in MIME or mime not in MIME[ext]:
        raise VerificationError(f'Incorrect Content-Type for {name}: {header!r}')
    if name.endswith(('.html','.js','.css','.json','.md','.csv')) and 'charset=' in header.lower():
        charset = header.lower().split('charset=', 1)[1].strip().split(';', 1)[0].strip('"')
        if charset not in ('utf-8', 'utf8'):
            raise VerificationError(f'Unsupported charset for {name}: {charset}')


def _fetch(opener, url: str, name: str, max_bytes: int) -> bytes:
    request = Request(url, headers={'Accept-Encoding': 'identity', 'Cache-Control': 'no-cache',
                                    'User-Agent': 'Dayflare-static-release-check/1.0'})
    try:
        with opener.open(request, timeout=12) as response:
            code = response.status
            if code != 200:
                raise VerificationError(f'{name}: HTTP {code} (expected 200)')
            content_encoding = response.headers.get('Content-Encoding', 'identity').lower().strip()
            if content_encoding not in ('identity', ''):
                raise VerificationError(f'{name}: encoded response {content_encoding!r}; request identity bytes')
            declared = response.headers.get('Content-Length')
            if declared:
                try:
                    length = int(declared)
                except ValueError as exc:
                    raise VerificationError(f'{name}: invalid Content-Length') from exc
                if length > max_bytes or length < 0:
                    raise VerificationError(f'{name}: invalid declared asset size {length}')
            _type(name, response.headers.get('Content-Type', ''))
            body = response.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise VerificationError(f'{name}: HTTP asset exceeds {max_bytes} bytes')
            if declared and len(body) != int(declared):
                raise VerificationError(f'{name}: incomplete HTTP body')
            return body
    except VerificationError:
        raise
    except Exception as exc:
        raise VerificationError(f'{name}: HTTP request failed: {type(exc).__name__}: {exc}') from exc


@dataclass(frozen=True)
class Verification:
    url: str
    manifest_sha256: str
    dataset_id: str
    method_version: str
    verified_assets: int
    total_bytes: int
    transport: str
    status: str = 'HTTP_BYTES_VERIFIED_NOT_BROWSER_VERIFIED'


def validate_niche_inventory(manifest: dict, expected_manifest_sha256: str) -> dict:
    """Keep historical inventories; admit only explicitly reviewed expanded pins."""
    assets = manifest.get('files_sha256')
    dec14_nav = expected_manifest_sha256 == DEC14_NAV_MANIFEST_SHA256
    nov23_weekday = dec14_nav or expected_manifest_sha256 == NOV23_WEEKDAY_MANIFEST_SHA256
    one_request = nov23_weekday or expected_manifest_sha256 == ONE_REQUEST_MANIFEST_SHA256
    weekday_csv = one_request or expected_manifest_sha256 == WEEKDAY_CSV_MANIFEST_SHA256
    dec03_weekday = weekday_csv or expected_manifest_sha256 == DEC03_WEEKDAY_MANIFEST_SHA256
    dec03 = dec03_weekday or expected_manifest_sha256 == DEC03_MANIFEST_SHA256
    dec1_weekday = dec03 or expected_manifest_sha256 == DEC1_WEEKDAY_MANIFEST_SHA256
    signal = dec1_weekday or expected_manifest_sha256 == SIGNAL_MANIFEST_SHA256
    edition_share = signal or expected_manifest_sha256 == EDITION_SHARE_MANIFEST_SHA256
    compact = expected_manifest_sha256 == COMPACT_MANIFEST_SHA256
    nov29 = edition_share or compact or expected_manifest_sha256 == NOV29_MANIFEST_SHA256
    latest = nov29 or expected_manifest_sha256 == LATEST_MANIFEST_SHA256
    v2 = latest or expected_manifest_sha256 == V2_MANIFEST_SHA256
    expected_assets = REQUIRED_ASSETS | ({V2_ROUTE} if v2 else set())
    if latest:
        expected_assets |= set(LATEST_ROUTE_PINS)
    if nov29:
        expected_assets.add(NOV29_ROUTE)
    if edition_share:
        expected_assets.add(EDITION_SHARE_ROUTE)
    if signal:
        expected_assets.add(SIGNAL_ROUTE)
    if dec1_weekday:
        expected_assets.add(DEC1_WEEKDAY_ROUTE)
    if dec03:
        expected_assets.add(DEC03_ROUTE)
    if dec03_weekday:
        expected_assets.add(DEC03_WEEKDAY_ROUTE)
    if weekday_csv:
        expected_assets |= set(WEEKDAY_CSV_PINS)
    if one_request:
        expected_assets.add(ONE_REQUEST_ROUTE)
    if nov23_weekday:
        expected_assets.update((NOV23_WEEKDAY_ROUTE, NOV23_WEEKDAY_CSV_ROUTE))
    if not isinstance(assets, dict) or set(assets) != expected_assets:
        raise VerificationError('Manifest must enumerate the expected M0 files')
    if (manifest.get('auxiliary_niche_atlas') != NICHE_RECEIPT
            or assets[NICHE_ROUTE] != NICHE_SHA256):
        raise VerificationError('Missing or changed dated 19-title atlas pin')
    if v2:
        if (manifest.get('auxiliary_niche_atlas_v2') != V2_RECEIPT
                or assets[V2_ROUTE] != V2_SHA256):
            raise VerificationError('Missing or changed versioned 19-title atlas pin')
    elif 'auxiliary_niche_atlas_v2' in manifest:
        raise VerificationError('Unexpected versioned atlas receipt')
    if latest:
        for route, digest in LATEST_ROUTE_PINS.items():
            if assets[route] != digest:
                raise VerificationError(f'Missing or changed reviewed dated asset pin: {route}')
        # The independent exact manifest hash binds all receipt metadata. Also
        # explicitly cross-check the newest diagnostic's source route and digest.
        atlas = manifest.get('auxiliary_additional_nov28')
        diagnostic = manifest.get('auxiliary_weekday_diagnostic')
        if (not isinstance(atlas, dict) or atlas.get('route') != LATEST_ATLAS
                or atlas.get('html_sha256') != LATEST_ROUTE_PINS[LATEST_ATLAS]
                or atlas.get('daily_observations') != 350
                or not isinstance(diagnostic, dict)
                or diagnostic.get('route') != LATEST_DIAGNOSTIC
                or diagnostic.get('html_sha256') != LATEST_ROUTE_PINS[LATEST_DIAGNOSTIC]
                or diagnostic.get('atlas_route') != LATEST_ATLAS
                or diagnostic.get('source_html_sha256') != LATEST_ROUTE_PINS[LATEST_ATLAS]
                or diagnostic.get('observation_window_utc') != ['2026-10-25', '2026-11-28']
                or diagnostic.get('title_histories') != 10
                or diagnostic.get('daily_observations') != 350
                or diagnostic.get('median_sensitive') != 3
                or diagnostic.get('adjacent_sensitive') != 2):
            raise VerificationError('Missing or inconsistent reviewed Nov 28 receipts')
    if nov29:
        if (assets[NOV29_ROUTE] != NOV29_SHA256
                or manifest.get('auxiliary_additional_nov29') != NOV29_RECEIPT):
            raise VerificationError('Missing or inconsistent reviewed Nov 29 receipt')
    elif 'auxiliary_additional_nov29' in manifest:
        raise VerificationError('Unexpected Nov 29 receipt')
    if compact and (assets['styles.css'] != COMPACT_CSS_SHA256
                    or assets['index.html'] != COMPACT_ROOT_SHA256):
        raise VerificationError('Missing or changed compact archive root/CSS pin')
    root_pin = DEC1_WEEKDAY_ROOT_SHA256 if dec1_weekday else (SIGNAL_ROOT_SHA256 if signal else EDITION_SHARE_ROOT_SHA256)
    css_pin = DEC1_WEEKDAY_CSS_SHA256 if dec1_weekday else (SIGNAL_CSS_SHA256 if signal else EDITION_SHARE_CSS_SHA256)
    if dec03:
        root_pin, css_pin = DEC03_ROOT_SHA256, DEC03_CSS_SHA256
    if dec03_weekday:
        root_pin, css_pin = DEC03_WEEKDAY_ROOT_SHA256, DEC03_WEEKDAY_CSS_SHA256
    if weekday_csv:
        root_pin = ONE_REQUEST_ROOT_SHA256 if one_request else WEEKDAY_CSV_ROOT_SHA256
    if nov23_weekday:
        root_pin, css_pin = NOV23_WEEKDAY_ROOT_SHA256, NOV23_WEEKDAY_CSS_SHA256
    if dec14_nav:
        root_pin, css_pin = DEC14_NAV_ROOT_SHA256, DEC14_NAV_CSS_SHA256
    if edition_share:
        if (assets[EDITION_SHARE_ROUTE] != EDITION_SHARE_SHA256
                or manifest.get('auxiliary_edition_share') != EDITION_SHARE_RECEIPT
                or assets[NOV29_ROUTE] != EDITION_SHARE_RECEIPT['source_html_sha256']
                or assets['index.html'] != root_pin
                or assets['styles.css'] != css_pin):
            raise VerificationError('Missing or changed edition-share release pin')
    elif 'auxiliary_edition_share' in manifest:
        raise VerificationError('Unexpected edition-share receipt')
    if signal:
        if (assets[SIGNAL_ROUTE] != SIGNAL_SHA256
                or manifest.get('auxiliary_signal_atlas') != SIGNAL_RECEIPT):
            raise VerificationError('Missing or changed specialist atlas pin')
    elif 'auxiliary_signal_atlas' in manifest:
        raise VerificationError('Unexpected specialist atlas receipt')
    if dec1_weekday:
        if (assets[DEC1_WEEKDAY_ROUTE] != DEC1_WEEKDAY_SHA256
                or manifest.get('auxiliary_dec1_weekday_diagnostic') != DEC1_WEEKDAY_RECEIPT
                or assets[SIGNAL_ROUTE] != DEC1_WEEKDAY_RECEIPT['source_html_sha256']):
            raise VerificationError('Missing or changed Dec 1 weekday diagnostic pin')
    elif 'auxiliary_dec1_weekday_diagnostic' in manifest:
        raise VerificationError('Unexpected Dec 1 weekday diagnostic receipt')
    if dec03:
        if (assets[DEC03_ROUTE] != DEC03_SHA256
                or manifest.get('auxiliary_additional_dec03') != DEC03_RECEIPT):
            raise VerificationError('Missing or changed Dec 3 atlas pin')
    elif 'auxiliary_additional_dec03' in manifest:
        raise VerificationError('Unexpected Dec 3 atlas receipt')
    if dec03_weekday:
        if (assets[DEC03_WEEKDAY_ROUTE] != DEC03_WEEKDAY_SHA256
                or manifest.get('auxiliary_dec03_weekday_diagnostic') != DEC03_WEEKDAY_RECEIPT
                or assets[DEC03_ROUTE] != DEC03_WEEKDAY_RECEIPT['source_html_sha256']):
            raise VerificationError('Missing or changed Dec 3 weekday diagnostic pin')
    elif 'auxiliary_dec03_weekday_diagnostic' in manifest:
        raise VerificationError('Unexpected Dec 3 weekday diagnostic receipt')
    if weekday_csv:
        if manifest.get('auxiliary_weekday_csv_exports') != WEEKDAY_CSV_RECEIPT:
            raise VerificationError('Missing or changed weekday CSV receipt')
        for panel in WEEKDAY_CSV_RECEIPT['panels']:
            if (assets[panel['route']] != panel['sha256']
                    or assets[panel['source_html']] != panel['source_html_sha256']):
                raise VerificationError('Missing or changed weekday CSV/source pin')
    elif 'auxiliary_weekday_csv_exports' in manifest:
        raise VerificationError('Unexpected weekday CSV receipt')
    if one_request:
        if (manifest.get('auxiliary_one_request_csv_export') != ONE_REQUEST_RECEIPT
                or assets[ONE_REQUEST_ROUTE] != ONE_REQUEST_SHA256
                or assets[SIGNAL_ROUTE] != ONE_REQUEST_RECEIPT['source_html_sha256']):
            raise VerificationError('Missing or changed one-request CSV/source receipt')
    elif 'auxiliary_one_request_csv_export' in manifest:
        raise VerificationError('Unexpected one-request CSV receipt')
    if nov23_weekday:
        if (manifest.get('auxiliary_nov23_weekday_diagnostic') != NOV23_WEEKDAY_RECEIPT
                or assets[NOV23_WEEKDAY_ROUTE] != NOV23_WEEKDAY_RECEIPT['html_sha256']
                or assets[NOV23_WEEKDAY_CSV_ROUTE] != NOV23_WEEKDAY_RECEIPT['csv_sha256']
                or assets[NICHE_ROUTE] != NOV23_WEEKDAY_RECEIPT['source_html_sha256']):
            raise VerificationError('Missing or changed Nov 23 weekday diagnostic pin')
    elif 'auxiliary_nov23_weekday_diagnostic' in manifest:
        raise VerificationError('Unexpected Nov 23 weekday diagnostic receipt')
    return assets


def _unique_manifest_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise VerificationError('Duplicate release manifest field')
        result[key] = value
    return result


def _reject_manifest_constant(value: str) -> None:
    raise VerificationError('Non-finite release manifest constant')


def _decode_release_manifest(raw: bytes) -> object:
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_manifest_object,
                          parse_constant=_reject_manifest_constant)
    except VerificationError:
        raise
    except (ValueError, UnicodeDecodeError) as exc:
        raise VerificationError('Invalid release manifest JSON') from exc


def verify(base_url: str, expected_manifest_sha256: str, *, allow_loopback_http: bool = False) -> Verification:
    https = origin(base_url, allow_loopback_http=allow_loopback_http)
    if not isinstance(expected_manifest_sha256, str) or not re.fullmatch('[0-9a-f]{64}', expected_manifest_sha256):
        raise VerificationError('A lowercase SHA-256 of the accepted manifest is required')
    opener = build_opener(NoRedirect())
    raw = _fetch(opener, base_url + 'release-manifest.json', 'release-manifest.json', MAX_MANIFEST_BYTES)
    if hexdigest(raw) != expected_manifest_sha256:
        raise VerificationError('Served manifest differs from independently accepted release SHA-256')
    manifest = _decode_release_manifest(raw)
    if not isinstance(manifest, dict) or manifest.get('dataset_id') != EXPECTED_DATASET or manifest.get('method_version') != EXPECTED_METHOD or manifest.get('observation_window_utc') != EXPECTED_WINDOW:
        raise VerificationError('Wrong dataset, method or observation window')
    assets = validate_niche_inventory(manifest, expected_manifest_sha256)
    identity=manifest.get('auxiliary_identity_dataset')
    if (not isinstance(identity,dict)
            or identity.get('dataset_id')!='m1-20261024-enru-curated-20'
            or identity.get('observation_date_utc')!='2026-10-24'
            or type(identity.get('observed_ids')) is not int
            or identity['observed_ids']!=20
            or identity.get('pageviews')!='not_collected'
            or identity.get('origin_authenticated') is not False):
        raise VerificationError('Missing or unsupported observed identity dataset receipt')
    companion = manifest.get('auxiliary_cross_subject_dataset')
    if (not isinstance(companion, dict)
            or companion.get('dataset_id') != 'm1-cross-subject-title-20261025'
            or companion.get('title_series') != 4
            or companion.get('daily_observations') != 140
            or companion.get('observation_window_utc') != EXPECTED_WINDOW
            or companion.get('retrieved_utc') != '2026-10-25'
            or companion.get('source_sample_sha256') != 'f159d102eca3e0406a785abde487754ac6cf35e1852cfc5de4235774c25168ba'
            or companion.get('historical_page_id_continuity') != 'not_verified'
            or companion.get('raw_http_bodies_in_release') is not False):
        raise VerificationError('Missing or unsupported cross-subject historical receipt')
    curated_receipt=manifest.get('auxiliary_curated_title_dataset')
    if (not isinstance(curated_receipt, dict)
            or curated_receipt.get('dataset_id') != 'm1-curated-20261023-d96477427ece'
            or curated_receipt.get('measured_series') != 20
            or curated_receipt.get('daily_observations') != 700
            or curated_receipt.get('source_candidate_sha256') != 'd96477427ece441302b11485f56a79703f77615b4a2b8cc98b4afaec078fc091'
            or curated_receipt.get('title_scoped') is not True
            or curated_receipt.get('historical_page_id_continuity') is not False):
        raise VerificationError('Missing or unsupported 20-series title history receipt')
    if manifest.get('input_archive_sha256') != assets['evidence/d02-20261018/source.zip']:
        raise VerificationError('Manifest source archive disagrees with served archive pin')
    total = len(raw)
    cross_assets = {}
    curated_assets = {}
    for name in sorted(assets):
        _path(name)
        expected = assets[name]
        if not isinstance(expected, str) or not re.fullmatch('[0-9a-f]{64}', expected):
            raise VerificationError(f'Missing or invalid SHA-256 for {name}')
        if name == '.nojekyll':
            # Pages treats this as a publication directive, not a visitor-facing
            # asset. Some hosts do not serve dotfiles at all.
            if expected != hexdigest(b''):
                raise VerificationError('Unexpected .nojekyll publication directive')
            continue
        path_url = base_url + quote(name, safe='/')
        raw_asset = _fetch(opener, path_url, name, MAX_ASSET_BYTES)
        total += len(raw_asset)
        if total > MAX_TOTAL_BYTES:
            raise VerificationError('Aggregate release response size exceeds budget')
        if hexdigest(raw_asset) != expected:
            raise VerificationError(f'{name}: served bytes differ from accepted manifest')
        if name in ('m1-cross-subject-20261025.json', 'm1-cross-subject-20261025.html'):
            cross_assets[name] = raw_asset
        if name in ('m1-curated-20261023.json', 'm1-curated-20261023.html',
                    'identities-m1-20261024.json'):
            curated_assets[name] = raw_asset
    # A self-consistent release manifest must not be sufficient to bless an
    # internally invalid title-history page, even with an external hash pin.
    try:
        actual = validate_assets(
            cross_assets['m1-cross-subject-20261025.json'],
            cross_assets['m1-cross-subject-20261025.html'])
    except (ValueError, KeyError, UnicodeDecodeError, TypeError) as exc:
        raise VerificationError(f'Invalid served cross-subject historical evidence: {exc}') from exc
    if actual != companion:
        raise VerificationError('Served cross-subject evidence differs from release receipt')
    try:
        curated_actual = validate_curated_assets(
            curated_assets['m1-curated-20261023.json'],
            curated_assets['m1-curated-20261023.html'],
            curated_assets['identities-m1-20261024.json'])
    except (ValueError, KeyError, UnicodeDecodeError, TypeError) as exc:
        raise VerificationError(f'Invalid served 20-series historical evidence: {exc}') from exc
    if curated_actual != curated_receipt:
        raise VerificationError('Served 20-series evidence differs from release receipt')
    # A Pages project root is the visitor's entry point, not /index.html.
    # A stale index at "/" must not be accepted merely because the explicitly
    # addressed /index.html and other assets happen to match the manifest.
    landing = _fetch(opener, base_url, 'index.html', MAX_ASSET_BYTES)
    if hexdigest(landing) != assets['index.html']:
        raise VerificationError('Visitor root HTML differs from accepted index.html')
    total += len(landing)
    if total > MAX_TOTAL_BYTES:
        raise VerificationError('Aggregate release response size exceeds budget')
    return Verification(base_url, expected_manifest_sha256, EXPECTED_DATASET, EXPECTED_METHOD,
                        len(assets) - 1, total, 'https' if https else 'local-loopback-http')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', required=True)
    parser.add_argument('--expected-manifest-sha256', required=True)
    parser.add_argument('--allow-loopback-http', action='store_true',
                        help='Testing ONLY: local numeric loopback, never public live verification')
    args = parser.parse_args()
    try:
        result = verify(args.base_url, args.expected_manifest_sha256,
                        allow_loopback_http=args.allow_loopback_http)
    except VerificationError as error:
        parser.exit(1, f'FAIL: {error}\n')
    print(json.dumps(result.__dict__, sort_keys=True))
    print('NOTE: HTTP bytes alone do not establish LIVE_VERIFIED; real browser and authorized Pages deployment remain separate.')


if __name__ == '__main__':
    main()
