# Historical title-window experiment — D02 (2026-12-05)

Refs #14 and D02 PARTIAL. The specialist Dec 1 atlas provides a pinned
140-day-value subset: Bandy and Angband, both EN and RU. The experiment
compares its 28 Oct–1 Dec 2026 UTC window with 29 Oct–2 Dec 2025 and
30 Oct–3 Dec 2024. The shifts are exactly 52/104 weeks, aligning weekdays,
not exact calendar dates. Bandy is a calendar-effect candidate, Angband
a contrast example rather than a validated negative control.

The existing identified sequential Analytics client and strict 35-day
parser are reused for eight historical requests (280 daily values).
No zero inference, automatic retry, current-window reacquisition,
cross-edition equivalence or historical page-ID continuity is implied.
A failure rejects the bundle; the workflow log records the failing step.
The accepted-master-only workflow retains raw decoded JSON, HTTP status,
request/retrieval times, body/wire digests, pinned current HTML, JSON and
HTML summaries for 30 days. No schedule or deployment. The existing
atlas/CSV are untouched.

The output keeps latest weekly volume, adjacent-week change, exact
four-week-median change and relative lift (unavailable for zero baseline)
separate. Three narrow annual windows cannot establish recurring
seasonality, a causal explanation, or freeze lifecycle thresholds.
A later acceptance must independently check actual bytes, exact counts,
dates, source scope, deterministic report replay and real browser
screenshots before any public release. No observations are claimed by
this implementation itself.

Provider policy checked 2026-12-05:
- https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/access-policy.html
- https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/troubleshooting.html

Analytics data is CC0, not article text/images. Missing days can represent
zeros or unavailable data; do not impute.

Offline: `python -m unittest discover -s tests -p 'test_m1_season_window.py' -v`.
Collection: `python -m tools.m1_season_window PINNED_READER.html NEW_OUTPUT_DIR`.
