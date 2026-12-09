# M1 signal coverage — separate editorial panel (2026-12-04)

Refs #14, D02 PARTIAL, D03, D08. This is a new bounded acquisition
lane, not a change to any accepted atlas or refresh cohort.

Ten candidate titles, one per edition/subject cell: Phenakistoscope /
Фенакистископ (culture), Locus Award / Локус (премия) (books),
Angband (video game) / Angband (games), Crookes radiometer /
Радиометр Крукса (science), Bandy / Хоккей с мячом (sport).
Selection is deliberately biased towards specialist topics and possible
calendar effects. No candidate has been measured by this selection; low
volume, seasonal behavior and cross-edition equivalence are hypotheses only.
The current title lookup and independent ID re-query must establish eligibility.

The [separate accepted-master evidence workflow](../.github/workflows/m1-signal-coverage.yml)
reuses existing discovery, independent ID, handoff and source verifiers.
The fixed input is [the ten-title panel](../examples/m1_curated_signal_10_enru.json).
The original additional cohort's refresh floor is deliberately not applied to
a different cohort. The generic complete-cohort gate is reused without changing
its implementation. Internal staging paths retain their existing additional-*
names for compatibility with the verifier; uploaded artifacts use m1-signal-*.

Acceptance: ten independently re-queried local identities and 350 complete
daily title-scoped counts, or retained exclusion/failure evidence without a
successful atlas. No replacement titles, zero filling or title-only identity
stitching. Two deterministic builds of the existing local reader must match.
Later review must inspect exact source bytes, dates, counts and real browser
screenshots before separate publication; no release or lifecycle claim here.

Evaluate the real minimum weekly baseline and distinguish volume, absolute
delta, median-relative delta and adjacent-week delta. A 35-day cohort cannot
establish annual seasonality, historical continuity or return-from-quiet
thresholds. A missing day is unavailable: Wikimedia documents that zero
and unloaded observations may both be absent. Preserve the existing
complete-window contract rather than impute zero. Current title metadata
does not establish historical page-ID continuity. No people, cause or
edition-wide ranking claims.

Source policy checked 2026-12-04:
- https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/access-policy.html
- https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/troubleshooting.html

Analytics data is CC0; do not extend that to article content. Use existing
identified sequential clients, no retry loop, bounded 10 title + 10 ID + 10
history requests, 30-day artifact retention, read-only permissions, no
deployment, no recurring trigger. Prior historical releases remain immutable.

Offline regression: `python -m unittest discover -s tests -p 'test_m1_signal_coverage.py' -v`.

## Dated visitor acceptance (Dec 1 observations)

Accepted-master acquisition [47273633226](https://github.com/drevendev/Dayflare/actions/runs/47273633226)
retained ten histories, 350 observations (28 Oct–1 Dec UTC), with no exclusions.
The [independent replay](https://github.com/drevendev/Dayflare/issues/14#issuecomment-7403487323)
pins source ZIP 15812830799 and preview ZIP 15812132094. The new signal-visitor
job in the existing read-only M1 visitor workflow replays those exact bytes,
requires ten stable local IDs, all 50 weekly totals and three opposite-sign cards,
and builds a distinct historical candidate twice. It checks keyboard, narrow
layout, empty/search/edition filters, 15 filtered weekly CSV rows and a Bandy
EN/RU pair with 70 daily CSV rows and dataset-bound share restoration at
320/390/1280 px. This is a local HTTP candidate, not publication; separate
review, served-byte verification and visual acceptance are still required.
No new observations or lifecycle threshold are implied.

## Separate low-volume candidate extension (2026-12-09)

[Ten additional candidate titles](../examples/m1_curated_low_volume_10_enru.json)
cover five subjects and both editions: Praxinoscope / Праксиноскоп;
Mythopoeic Awards and Премия Андрея Белого; Dungeon Crawl Stone Soup and
Dungeon Crawl (игра); Geissler tube and Крутильные весы; Korfball / Корфбол.
The book, game and science entries are independent selections, not translation
pairs; all relations remain ambiguous. These are editorial hypotheses about
specialist traffic, not measured low-volume or returning examples. The candidate
article pages were inspected on 9 December 2026; title and numeric ID eligibility
must still be checked in the target runtime, not inferred from article links.

The [new entry point](../.github/workflows/m1-low-volume-coverage.yml) invokes the
existing signal acquisition workflow with the fixed low-volume cohort; the
original entry point and artifact prefix remain unchanged. The new lane uses
its own artifact prefix and shares the existing concurrency group, so the two
cohorts cannot make simultaneous source calls. At most ten title lookups, ten
independent ID lookups and ten complete-history requests, with no scheduled
trigger, no retry loop, no refresh floor from another cohort and no publish.
On the first merge the existing workflow-file push trigger may also run the
original signal cohort; each lane remains independently bounded.

Acceptance: 10 exact local identities and 350 dated requests, or explicitly
retained exclusion/failure evidence without a valid atlas. Preserve unknown days
rather than filling zeros, per the [Analytics troubleshooting reference](https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/troubleshooting.html)
(checked 2026-12-09), and follow the [access policy](https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/access-policy.html)
(identified sequential client; CC0 metrics only). Evaluate observed weekly
baseline and absolute/relative/adjacent change separately after real acquisition;
no frozen low-volume threshold, seasonality or title-identity continuity claim.
Review retained source bytes and deterministic preview independently before
public browser acceptance. Existing dated cohorts and publication are untouched.

Offline: `python -m unittest discover -s tests -p 'test_m1_low_volume_coverage.py' -v`.
