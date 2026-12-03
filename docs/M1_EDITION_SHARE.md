# Edition-share diagnostic (bounded D08 descriptive increment)

Refs #14 / #12. This optional, unpublished reader compares the explicitly selected
EN/RU Master and Margarita title histories in the immutable Nov 29 atlas.
It adds no lifecycle classifications or historical identity assertion. The
canonical atlas, raw counts, CSV, methods and historical URLs remain unchanged.

Use the exact Nov 29 HTML (SHA-256 `825d716ac7711b61c067fc53a9beeeab659fc10d6d0d3e03dd938d4c792a2a9e`).
Supply original aggregate JSON bodies from the following Wikimedia endpoints
(35 complete UTC dates, same access and agent filters):

- https://wikimedia.org/api/rest_v1/metrics/pageviews/aggregate/en.wikipedia/all-access/user/daily/2026102600/2026112900
- https://wikimedia.org/api/rest_v1/metrics/pageviews/aggregate/ru.wikipedia/all-access/user/daily/2026102600/2026112900

Acquisition is separate; retain request URLs, retrieval timestamps, HTTP status,
checksums and original bodies. Use identified sequential requests under the
[API access policy](https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/access-policy.html)
(CC0 API data; reviewed 2026-12-03). The reader hashes supplied bytes, not provider
authentication. Local acquisition failed DNS on 2026-12-03.

```sh
python -m tools.m1_edition_share dayflare-10-2026-11-29.html --en-aggregate en.json --ru-aggregate ru.json --html > edition-share.html
python -m unittest discover -s tests -p test_m1_edition_share.py -v
```

Omit either aggregate argument to retain raw views with an explicit unavailable
basis. Malformed supplied inputs fail closed. Five disjoint seven-day windows;
ratio of sums times one million, never the mean of daily ratios. JSON retains
exact rational values, denominators, stable edition/page IDs and source hashes.
Display rounds to four decimal places. No population, unique-reader or causal
inference. Synthetic unit tests do not establish measured denominators.

Later acceptance: replay against the pinned full HTML and independently retained
real aggregate responses, reconcile all 70 title days and 70 denominator days,
inspect real 320/390/1280 browser layouts, keyboard and source links. Only then
consider a separately reviewed historical Pages route; no existing release gate
changes. D02 remains PARTIAL.

## Accepted-master evidence job

The proposed `m1-edition-share-evidence.yml` is read-only and has no schedule.
On an accepted master change to the diagnostic/evidence files (or explicit master
manual dispatch), the fixed Nov 29 reader is checked out by immutable commit.
Four sequential Wikimedia GETs use the existing bounded, identified transport;
new title responses must equal all 70 retained title days, and both aggregate
responses must provide 70 complete positive-denominator days. Any mismatch fails
closed without replacing historical bytes. The two CLI formats are built twice;
weekly totals and exact ratios are independently reduced from the validated rows.
Source artifacts retain decoded original bodies, transport metadata and output
hashes before the separate Chromium check, for 30 days. Browser acceptance covers
320/390/1280 widths, exact table values, no JavaScript, keyboard source links and
missing RU basis. This is runtime-reported local HTTP evidence, not publication.
Independent artifact and screenshot inspection precedes any Pages release.
