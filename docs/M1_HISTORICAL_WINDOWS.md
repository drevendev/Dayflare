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


## Offline visitor edition — original acquisition replay

The accepted-master [run 47488159160](https://github.com/drevendev/Dayflare/actions/runs/47488159160)
completed the eight requests on 5 December 2026 UTC. Its
[original artifact 15918933083](https://github.com/drevendev/Dayflare/actions/runs/47488159160/artifacts/15918933083)
is 43,067 bytes, SHA-256 `4d5af594ebb2ae1591bd3eecf6f3fafd95bf704a4d7574fbb1c4da4c4fe99cc4`,
and expires 4 January 2027 at 06:18:01 UTC. GitHub sign-in may be required.
The separate offline reader replays the eight decoded body hashes, dates,
filters, 280 historical and 140 pinned current daily counts, and all 60 weekly
totals and 12 exact summaries before rendering. It never makes a network
request, changes the original v1 report or retriggers collection.

`python -m tools.m1_season_visitor ORIGINAL_ARTIFACT.zip NEW_VISITOR.html`

The reader exposes all five weekly volumes, exact median and signed absolute
changes, readable relative percent and its exact ratio; zero median remains
unavailable. The 2024/2025/2026 English Bandy relative changes are
+33.50%, +6.87%, −11.16%; Russian Bandy +0.78%, +13.40%, −7.32%.
These bounded title histories illustrate why a fixed annual label is premature.
No independent upstream transport authentication, compressed-wire byte replay,
historical identity continuity, causal or annual-seasonality claim follows.

Local Python replay and three synthetic regression tests passed; the generated
reader SHA-256 is `6571100193be33b9851e62718ac88d820e235aa3bdbea2998aa4837092cab306`.
Two independent output paths produced identical bytes. Local file navigation
was blocked by browser policy (ERR_BLOCKED_BY_ADMINISTRATOR), so real browser
and visual acceptance remain outstanding; structural output checks found 12
cards, 60 exact weekly totals, 48 metrics and four current-history links.
Before publication, preserve the original artifact durably under the existing
retention rules, run ordinary hosted browser acceptance at 320/390/1280 with
keyboard and no overflow, inspect screenshots, and use the separate reviewed
Pages release route. This is not a deployment. D02 remains PARTIAL.
