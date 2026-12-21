# Explore reversal magnitude across two historical windows

Refs #14 and [#496](https://github.com/drevendev/Dayflare/pull/496).
Regenerate the exact November 21 / December 8, 2026 comparison CSV using
[the original-ZIP comparison instructions](M1_30_SOURCE_CAPSULE.md#compare-two-overlapping-dated-30-title-source-windows),
which produce `window-comparison.csv`. Keep that filename for the commands below.
The SHA-256 pin is `4f6399a4760aa4a1b621fa3445390f5ed03c61b49e45c9fa4764fc4bc471e1ce`.
Other files are rejected; this is a dated diagnostic, not a generic importer.

```sh
python -m tools.m1_30_reversal_floors window-comparison.csv summary.csv
python -m tools.m1_30_reversal_floors window-comparison.csv details.csv --details
```

Both destinations must be new. No source requests or writes to inputs.
Summary: 36 rows (12 floor combinations × all/EN/RU). Details: 720 rows
(30 histories × 12 combinations × 2 metrics), including stable local IDs,
the signed change and corresponding baseline for both windows, and the
reason each metric passes or fails. Fractions such as `1/2` are exact
rational values, not rounded decimal strings. The input pin, date and
diagnostic version accompany every row. Source CSV provenance remains intact.

An opposite sign requires strictly positive versus negative change; a zero
transition is separate. Both dated changes must meet the chosen absolute
floor and percentage of their own basis, reconstructed as final-week count
minus signed change. Zero basis makes a requested relative floor unavailable
after absolute eligibility. Each status reports the first applicable reason.
With no floors, 14 median and 13 previous-week reversals occur, 8 in both.
At 100 requests, those counts are 7 / 8 / 3; at 5%, 5 / 3 / 0.
These are exploratory cutoffs, not recommended thresholds or lifecycle labels.
The 35-day windows share 18 days; the selected cohort is not representative,
the observations are title-scoped requests, not people, and overlap agreement
does not establish causation, seasonality or historical identity continuity.
No change to the original CSV, atlas, publication or measurement method.

Prior experiment: [D02 floor sensitivity](https://github.com/drevendev/Dayflare/issues/14#issuecomment-7754471474).
Local reference outputs (SHA-256, CRLF CSV):
- summary: `685d893c79b3a701cfb1a1f2ff591b205323e101234b7eda44f99334cfe6c23c`
- details: `e48335483cb57f259313ae76d0de34b4cec5773b2705abd2d3dbc8b370c040cc`

D02 remains PARTIAL. No real data is added to the repository.

## Matched UTC-weekday sensitivity across both windows

Using the same two original ZIPs (earlier first), run:

```sh
python -m tools.m1_30_window_weekday earlier.zip later.zip weekday-reversals.csv
```

The tool pins both original archives and the existing comparison CSV, validates the
source receipts, and refuses an existing output. It exports 480 rows (30 identities ×
8 scenarios × 2 metrics). `none` is the observed seven-day analysis; Mon–Sun each
omit the same actual UTC weekday from all ten weeks, even when the windows start
on different weekdays. Compare six-day totals only against six-day totals. Deltas
are exact rational values; `opposite` means strictly opposite nonzero signs, and
`zero_transition` is separate.

On the pinned originals, 14 median and 13 previous-week strict reversals occur in
the full windows; 10 and 8 respectively survive every matched weekday omission.
Five and seven other histories respectively show an opposite sign in at least one
omission although not in the full-window result. The 18 overlapping days are
shared evidence, not independent samples. This is a robustness diagnostic for
selected title-scoped requests, not statistical confidence, new measurements,
causation, lifecycle classification or a publication. D02 remains PARTIAL.

Local reference CSV SHA-256: `cc8e89f898de942e09678c762c9ea415b0dba211de7de455e842ef9a00bb9b0f`.

### Read the weekday scenarios offline

Run the following on the exact `weekday-reversals.csv` generated above:

```sh
python -m tools.m1_30_weekday_reader weekday-reversals.csv weekday-reversals.html
```

Open the new HTML file locally. Its two summaries distinguish full-window reversals
that survive all seven omissions, sensitive full-window reversals, and omission-only
reversals. Expand a metric for any of the 30 histories to see all eight scenarios,
including exact signed deltas and zero transitions. The reader needs no JavaScript,
network assets or new source requests. It rejects a different CSV digest or existing
output path; the CSV stays unchanged. This is a dated offline report, not a hosted
release or a validated lifecycle classification. Browser acceptance is separate.

## Joint reversal robustness

The two signed measures answer different questions. A joint reversal requires
both the median-relative delta and the previous-week delta to have strictly
opposite nonzero signs between the two dated windows, in the same scenario.
It does not require the two measures to have the same sign within a window.

| Category | Histories | Definition |
| --- | ---: | --- |
| Stable | 5 | Joint reversal in the full windows and all seven omissions |
| Full-sensitive | 3 | Joint reversal in the full windows but not every omission |
| Omission-only | 5 | Joint reversal in at least one omission, but not the full windows |
| None | 17 | No joint reversal in any of the eight scenarios |

Eight of 30 histories reverse both measures in the full windows. Only five
retain both reversals in every omission. Exact scenario counts:

| Scenario | Full | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Joint reversals | 8 | 11 | 8 | 8 | 7 | 9 | 10 | 10 |

Generate `weekday-reversals.csv` using the preceding section or the
[retained-November capsule recipe](M1_30_SOURCE_CAPSULE.md#reproduce-matched-weekday-reversals-after-the-november-original-expires).
Then, from the repository root:

```sh
python -m tools.m1_30_joint_weekday weekday-reversals.csv joint.json
```

The input must match the pinned 480-row CSV above. Use a new destination on a
filesystem supporting hard links. The JSON contains all 30 local identities,
category and matching scenario names, the two window end dates and the method
and source pin. The exact accepted output SHA-256 is
`991a71cd1d7da025d9b94a5a04a82ae0f3a02df547ecec9cf88cc38fb38004e1`
([actual CLI receipt, 17 December 2026](https://github.com/drevendev/Dayflare/pull/506#issuecomment-7792728618)).

The 35-day windows ending 21 November and 8 December 2026 UTC share 18 days.
The matched omissions are correlated perturbations, not independent samples,
probabilities or confidence intervals. These selected title-scoped requests are
not people, causal explanations or lifecycle classifications. No new provider
requests, public atlas release or threshold decision is implied. D02 remains PARTIAL.

### Explore a minimum joint reversal magnitude

To test a hypothetical minimum absolute change, use a separate new destination:

```sh
python -m tools.m1_30_joint_weekday weekday-reversals.csv joint-floor-100.json --absolute-floor 100
```

A scenario qualifies only when both metrics reverse strictly and all four signed
deltas have magnitude at least 100 requests (inclusive). Exact half-integer
median changes are not rounded. Categories now describe qualifying scenarios,
not unfiltered reversals; the positive-floor output uses method
`joint-matched-weekday-absolute-floor-v1` and records the chosen floor.
The same numerical cutoff is applied to raw six-day or seven-day deltas within
each matched scenario; it is not normalized by duration or a relative baseline.
The example cutoff is exploratory, not a validated or recommended threshold.
Omitting the flag or specifying zero preserves the original JSON bytes and method.
No new measurements or lifecycle classification are implied.

#### Worked comparison: 0 vs 100 requests

On the exact 480-row input pinned above, the two runs give:

| History category | No floor | 100 requests |
| --- | ---: | ---: |
| Stable | 5 | 2 |
| Full-sensitive | 3 | 1 |
| Omission-only | 5 | 3 |
| None qualifying | 17 | 24 |
| Total | 30 | 30 |

| Scenario | Full | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No floor | 8 | 11 | 8 | 8 | 7 | 9 | 10 | 10 |
| 100 requests | 3 | 5 | 2 | 3 | 3 | 3 | 5 | 4 |

For this cohort, the illustrative cutoff reduces full-window joint reversals
from eight to three and stable qualifying histories from five to two.
A history in the last category need not have unchanged attention: it simply
has no joint reversal satisfying the selected cutoff in any of these eight
scenarios. Category totals are not a per-history transition matrix.

The accepted 100-request JSON is 6,658 bytes, SHA-256
`196e50265804327679d63cc83baf8491484fb637c0f2dbe2be29700fa1172408`.
The [17 December 2026 real-source CLI receipt](https://github.com/drevendev/Dayflare/pull/509#issuecomment-7805745240)
records identical repeated output and independent verification of all 480
joint-scenario decisions across both cutoffs. The zero-floor output retains
the original digest above. These two overlapping dated windows and selected
histories cannot validate a general threshold or statistical confidence.

### Filter and compare individual histories in a spreadsheet

Generate two new CSV files from the same pinned 480-row input:

```sh
python -m tools.m1_30_joint_weekday weekday-reversals.csv joint.csv --csv
python -m tools.m1_30_joint_weekday weekday-reversals.csv joint-floor-100.csv --csv --absolute-floor 100
```

Each UTF-8 CSV contains 30 data rows and 20 columns, including the local
identity, title, subject, category, eight binary scenario flags, qualifying
scenario count, selected floor, method, dates, source pin and limits.
Import as UTF-8; filter by category or compare the same local identity
across the two files. `full` means the seven-day analysis; Mon–Sun each
mean a matched six-day omission. A 0 flag means the joint condition did not
qualify, not zero pageviews. Titles and subjects are spreadsheet-escaped
when needed. The default JSON and its pins remain unchanged; both CSV
destinations must be new. No public download or new measurements are implied.

### Compare several exploratory floors in one table

Use a new destination and choose up to 16 distinct nonnegative integer cutoffs:

```sh
python -m tools.m1_30_joint_weekday weekday-reversals.csv joint-sweep.csv --floor-sweep 0 25 50 100 200
```

The UTF-8 CSV contains one row per cutoff in ascending order, with all four
category counts, all eight scenario counts, source digest, dates, cohort size
and the underlying method. The `full` column is the seven-day scenario; the
weekday columns are separate matched six-day omissions. Counts within each
scenario cannot increase with the cutoff, but individual category counts
need not be monotonic. Zero retains the original no-floor definition.
The example cutoffs are exploratory, not recommended thresholds. The sweep
cannot be combined with `--csv` or `--absolute-floor`. Existing JSON and
per-title CSV outputs, the input pin, and no-replace destination rule are
unchanged. No new measurements or public release are implied.

### Read the floor comparison without JavaScript

Generate a new offline HTML report directly from the same pinned 480-row input:

```sh
python -m tools.m1_30_floor_reader weekday-reversals.csv joint-floors.html
```

The default cutoffs are 0, 25, 50, 100 and 200 requests; use `--floors`
with up to 16 distinct nonnegative integers to select other exploratory cutoffs.
The report provides same-scale category bars, exact counts, native cutoff
anchors and expandable scenario tables. It embeds the input and sweep CSV
SHA-256 digests, requires no JavaScript or network resources, and uses the
existing no-replace destination writer. Reproduce the CSV separately using the
command above. None qualifying does not imply unchanged attention. This is
an offline historical diagnostic, not a public deployment or a recommended
threshold. Native archived-source browser acceptance remains separate.

### Prepare a separate historical hosted candidate (not published)

The fixed five-cutoff edition is an explicit opt-in; the offline output and
custom-cutoff CLI are unchanged. Use new destinations in the same directory:

```sh
python -m tools.m1_30_joint_weekday weekday-reversals.csv joint-floors-30-2026-12-08.csv --floor-sweep 0 25 50 100 200
python -m tools.m1_30_floor_reader weekday-reversals.csv joint-floors-30-2026-12-08.html --historical-edition
```

The two dated files must be siblings at the root of a candidate site. The
historical copy and two links (exact aggregate CSV and return to the atlas)
are the only HTML changes; the earlier offline HTML remains byte-identical.
Expected candidate HTML SHA-256:
`ce4fda751517dcfb813af9beb1a965713ce7293ce6bfd7dc06380e468197858e`.
Expected sweep CSV SHA-256:
`53957533c108e2d864c72881da6b77b26beb8e880ace46d2e336f5541ecf6714`.
This is not a release or a claim that either URL is served. A later Pages PR
must preserve historical assets and pass the existing native review gate,
actual root navigation, keyboard, exact download and public HTTPS checks.
No new provider requests or lifecycle threshold decision.
