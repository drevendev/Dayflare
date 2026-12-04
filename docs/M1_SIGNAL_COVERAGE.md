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
