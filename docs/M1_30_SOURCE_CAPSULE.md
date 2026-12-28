## Compact source capsule (offline, not a publication)

The 30-title Actions ZIP includes duplicate stages, HTML and screenshots. The optional
source capsule preserves only the 33 exact UTF-8 source members (candidate, seeds,
source receipt and 30 decoded response bodies) as a bounded XZ/base64 text file. It is
**not** the original Actions ZIP or browser receipt. Keep those separately. No new
provider request is needed. Independently review the original ZIP pin before packing
and the capsule pin before replay. A pin asserted inside the capsule is not proof
that its members originated from that ZIP; review the exact byte round-trip first.

```sh
python -m tools.m1_30_source_capsule pack original.zip source.xz.b64 \
  --original-sha256 ORIGINAL_SHA256
python -m tools.m1_30_source_capsule replay source.xz.b64 new-preview \
  --original-sha256 ORIGINAL_SHA256 --capsule-sha256 CAPSULE_SHA256
```

Use a new destination. Pack writes and flushes the complete capsule to a temporary
file in the destination directory before linking its final name without replacement.
Ordinary write, flush or link failures do not expose a partial final capsule;
the filesystem must support same-directory hard links. Existing files are never
replaced. This is not a guarantee of backup or power-loss durability.
Replay calls the existing source verifier and renderer with
the historical retrieval timestamp. It does not certify independent provider origin,
new browser acceptance, page-ID continuity, release or Pages deployment. Keep the
older retained dated evidence unchanged. The current capsule schema is bounded to
30 titles and does not enroll new trust automatically.

```sh
python -m unittest discover -s tests -p 'test_m1_30_source_capsule.py' -v
```

### Export distinct weekly signals for analysis

After independently verifying the retained capsule, export one row per selected title
without a new provider request or HTML build:

```sh
python -m tools.m1_30_signal_csv evidence/m1-30-20261124-source.xz.b64 signals.csv \
  --original-sha256 1721869d687dd5f1b08b9ba9dcd963f8477299151f7f1c5f24090222c14fc305 \
  --capsule-sha256 10d7fa4ed4b7c2bdab98d3c7d4c64a70d12b27aa15df5d4fd67f16194b93c543
```

The exporter checks the original retained bodies with the existing source verifier.
The CSV contains 30 data rows and 25 columns, plus its header row. The rows
contain the five exact weekly totals, four-week median, signed
median delta, adjacent-week step and exact relative lift as a rational numerator
and denominator (multiply by 100 for percent; both blank for zero baseline).
The opposite-nonzero-sign flag distinguishes conflicting directions, not zero
ties or lifecycle classifications. The Nov 21 sample has seven such histories.
Rows retain observation/retrieval dates, dataset/method, title-scoped source filters,
source endpoint and body/candidate hashes. The output is local, selected-cohort
evidence, not an authenticated provider origin, live release or a ranking of people.
A synthetic receipt is rejected; an existing CSV is never overwritten. Both export
routes expose the final filename only after writing and flushing all verified bytes
in the destination directory. The destination filesystem must support hard links;
if not, use a new filename on a supported local filesystem. A failed write or link
leaves no partial final CSV, and ordinary failures remove the temporary file.

If you already have the independently pinned original 30-title Actions ZIP
(for example the separately dated December 8 candidate's source), skip capsule
creation and export the same CSV schema directly:

```sh
python -m tools.m1_30_signal_csv original.zip weekly-signals.csv \
  --original-zip --original-sha256 ORIGINAL_SHA256
```

This checks the exact ZIP pin, bounded source-member inventory and complete
retained-body agreement before creating the CSV. Use a new filename; the
existing capsule command and its bytes are unchanged. Only the source members
are needed for this export: this does not replay the ZIP's browser receipt or
establish public availability. Keep each dated cohort separate.

### Export exact daily observations without a browser

Use the same verified source ZIP or capsule and a new filename; add `--daily`
to select all 1,050 daily rows rather than the default weekly signals:

```sh
python -m tools.m1_30_signal_csv original.zip daily-requests.csv \
  --original-zip --original-sha256 ORIGINAL_SHA256 --daily
```

With a capsule use the existing `--capsule-sha256` mode instead of
`--original-zip`. The output is UTF-8/CRLF with the same five columns and order
as the reader's full no-JavaScript daily CSV: `utc_date`, `project_page_id`,
`requests`, `dataset_id`, `method_version`. All 30 histories have 35 complete
UTC dates. The order follows the reader's absolute median-change ordering
within the selected cohort, not a population ranking. Retain the source receipt
alongside the CSV for title, subject, endpoint, access/agent and retrieval
metadata. The export validates all retained source bodies before producing
output; it does not build HTML, contact Wikimedia, overwrite an existing
destination, or establish independent upstream authentication or publication.
Omitting `--daily` preserves the existing weekly CSV schema and behavior.


### Explain an adjacent-week change by its seven matched UTC dates

Export 210 rows (seven per title history) from the same verified 30-title source.
Each row gives the previous and latest matched weekday's exact request counts,
their signed difference and the full adjacent-week step. The seven differences
sum to the weekly step; **do not sum the repeated weekly-step column**. This is
an arithmetic decomposition, not attribution of the median change, a causal
explanation, a forecast or a lifecycle classification. The date pair is explicit
because the windows need not start on Monday.

```sh
python -m tools.m1_30_adjacent_days original-dec08.zip adjacent-days.csv \
  --original-zip \
  --original-sha256 c2987debc6b81e61b4cbddb37c7d670b9e2e38eaf183e51d5d05e316f80d64e3
```

Use a new destination; the same independently pinned local capsule works with
`--capsule-sha256 CAPSULE_SHA256` instead of `--original-zip`. Source verification
and the atomic no-replace writer are reused; the previous weekly/daily exporters
and their bytes are unchanged. No new acquisition, public release or independent
provider authentication is implied.

### Read the adjacent-week differences visually offline

Build an HTML reader directly from the same verified source (not from an
unverified CSV). Open the resulting file to search titles, filter by edition
and weekly direction, expand seven daily bars and inspect exact date pairs
and sums. The chart scale is title-specific; totals are exact.

```sh
python -m tools.m1_30_adjacent_view original-dec08.zip adjacent-days.html \
  --original-zip \
  --original-sha256 c2987debc6b81e61b4cbddb37c7d670b9e2e38eaf183e51d5d05e316f80d64e3
```

As above, use a new destination; a pinned text capsule also works with
`--capsule-sha256 CAPSULE_SHA256` instead of `--original-zip`.
No external dependencies or network requests are needed. Without JavaScript,
the native expandable histories and exact tables remain available. This
historical offline reader is not a Pages deployment or independent browser
acceptance, and does not infer median attribution or causes.

### Compare two overlapping dated 30-title source windows

**Recommended for the fixed November/December comparison:** use the
[Git-retained November capsule recipe](#reproduce-matched-weekday-reversals-after-the-november-original-expires)
with `--earlier-capsule --comparison-only`. It does not need the expiring November
original ZIP. The December original or the independently pinned local December
capsule is still required. The generic recipe below remains useful when both
originals have been retained.

Given both independently pinned original Actions source ZIPs, produce a new
30-row, 31-column comparison CSV without rebuilding either HTML:

```sh
python -m tools.m1_30_window_compare original-nov21.zip original-dec08.zip window-comparison.csv \
  --earlier-sha256 1721869d687dd5f1b08b9ba9dcd963f8477299151f7f1c5f24090222c14fc305 \
  --later-sha256 c2987debc6b81e61b4cbddb37c7d670b9e2e38eaf183e51d5d05e316f80d64e3
```

The [Nov 21 original](https://github.com/drevendev/Dayflare/actions/runs/45424475639/artifacts/14935003422)
and [Dec 8 original](https://github.com/drevendev/Dayflare/actions/runs/48887800173/artifacts/16575152557)
are temporary Actions artifacts requiring sign-in (expire 24 December 2026 15:25 UTC
and 10 January 2027 22:22 UTC respectively); use separately retained originals
if expired. The independent [15 December reconciliation](https://github.com/drevendev/Dayflare/issues/12#issuecomment-7738019578)
found 540 identical common title/date observations (18 per title), 14 changes of
median-delta sign and 13 changes of previous-week-delta sign. This command adopts
the same contract with the existing canonical body verifier, not the independent script.

Both inputs must contain the same 30 local IDs, titles, subjects, filters, method
and provider lag, each with a complete 35-day UTC window. The earlier window
must end before the later one and overlap; every common day must agree exactly.
A difference, missing/extra identity, incompatible metadata or wrong ZIP pin
rejects the entire comparison before output. The CSV retains both original and
candidate pins, both dataset IDs and dates, exact overlap totals, the two separate
final-week counts and signed changes, and sign-change flags (including zero ties).
The destination must be new and support the existing atomic no-replace writer.

These are two dated selected cohorts, not independent samples or a stitched page
history. Overlap agreement does not authenticate Wikimedia transport, historical
page-ID continuity, lifecycle classifications, seasonality or causal explanations.
No new provider request, public deployment or change to existing exports is implied.

#### Explore the comparison in an offline reader

Use the same two verified ZIPs and pins with a new `.html` destination and
`--html` (instead of the default CSV):

```sh
python -m tools.m1_30_window_compare original-nov21.zip original-dec08.zip window-comparison.html \
  --earlier-sha256 1721869d687dd5f1b08b9ba9dcd963f8477299151f7f1c5f24090222c14fc305 \
  --later-sha256 c2987debc6b81e61b4cbddb37c7d670b9e2e38eaf183e51d5d05e316f80d64e3 --html
```

Open the resulting file locally. The no-JavaScript reader groups the 30 histories
by whether both, only one, or neither signed direction changed (including zero
transitions), with exact final-week counts and signed changes side by side,
window dates, shared-day totals, source pins and the SHA-256 of the corresponding
comparison CSV. The existing default CSV command remains unchanged. This is a
local historical comparison, not a published atlas, new acquisition or lifecycle
classification. An existing output is never replaced.

### Reproduce matched-weekday reversals after the November original expires

For the [480-row matched-weekday reversal diagnostic](M1_30_REVERSAL_FLOORS.md#matched-utc-weekday-sensitivity-across-both-windows),
the already retained November source capsule can replace the earlier original
ZIP. By default the December 8 original ZIP is still required; save it before
its own 10 January 2027 expiry, or use the explicitly pinned local capsule
option below. No new provider request is needed.

```sh
python -m tools.m1_30_window_weekday \
  evidence/m1-30-20261124-source.xz.b64 original-dec08.zip weekday-reversals.csv \
  --earlier-capsule
```

The opt-in mode checks the fixed accepted capsule SHA-256
`10d7fa4ed4b7c2bdab98d3c7d4c64a70d12b27aa15df5d4fd67f16194b93c543`
and original November pin, then runs the same source verifier, comparison
digest gate and no-replace writer as the two-ZIP mode. Both modes must
produce the same CSV SHA-256
`cc8e89f898de942e09678c762c9ea415b0dba211de7de455e842ef9a00bb9b0f`.
The capsule preserves exact source members, not the original ZIP or its
browser evidence. The general comparison command above still requires both originals.
No publication, new measurements or lifecycle classification is implied.

To reproduce the exact 30-row, 31-column historical comparison CSV instead,
use the same pinned inputs and select `--comparison-only`:

```sh
python -m tools.m1_30_window_weekday \
  evidence/m1-30-20261124-source.xz.b64 original-dec08.zip window-comparison.csv \
  --earlier-capsule --comparison-only
```

The command writes the already validated comparison bytes only after both source
checks and the fixed comparison SHA-256
`4f6399a4760aa4a1b621fa3445390f5ed03c61b49e45c9fa4764fc4bc471e1ce` agree.
Use the output with the [reversal-floor diagnostic](M1_30_REVERSAL_FLOORS.md).
The default 480-row weekday output and generic comparison command are unchanged.
Use a new output filename. The default later input remains the December original.

For a directly usable offline reader from the same pinned inputs, replace
`--comparison-only` with `--comparison-html` and choose a new HTML filename:

```sh
python -m tools.m1_30_window_weekday \
  evidence/m1-30-20261124-source.xz.b64 original-dec08.zip window-comparison.html \
  --earlier-capsule --comparison-html
```

Open the file locally. Both source checks, the fixed comparison CSV digest
and the exact historical HTML digest must agree before the file is written.
The HTML and CSV output flags are mutually exclusive. The optional local
December capsule below works with this mode too. This is the existing
historical reader, not a new dataset or a public release.

The native archived-source acceptance workflow also renders this exact pinned
comparison CSV twice into the offline reader and checks its SHA-256
`08e18e748487ac8d9d5776a1ed43d0a18fdd4d9e5434488b5f37d7e438eb6d0b`, keyboard navigation and 320/390/1280px geometry.
The retained derived browser evidence is not a public release or a substitute
for the original archives. The generic two-ZIP `--html` command remains unchanged.


#### Optional local December source capsule

The independently checked December original (artifact 16575152557, expiring
10 January 2027 22:22 UTC) can be packed locally before expiry with the existing
capsule command. The 20 December 2026 byte-round-trip check is recorded in
[#12](https://github.com/drevendev/Dayflare/issues/12#issuecomment-7890255815).
A deterministic local pack/unpack preserved all 33 source members and all 1,050
daily observations; the exact candidate capsule is 18,569 bytes, SHA-256
`d073af418e7f6674926c6dad82dee23aecd82fa49739c6095d5ebd74fbe5f22e`.
It is not a Git-retained or publicly downloadable source. Keep a separately
verified local copy and retain the original ZIP and browser evidence separately.

```sh
python -m tools.m1_30_source_capsule pack original-dec08.zip dec08-source.xz.b64 \
  --original-sha256 c2987debc6b81e61b4cbddb37c7d670b9e2e38eaf183e51d5d05e316f80d64e3
python -m tools.m1_30_window_weekday \
  evidence/m1-30-20261124-source.xz.b64 dec08-source.xz.b64 weekday-reversals.csv \
  --earlier-capsule --later-capsule
```

The opt-in later mode requires the exact capsule pin above and the same original
ZIP pin; it never learns a new pin from the supplied file. If a local pack
produces different bytes, do not substitute its digest. Both input modes still
pass the existing canonical source verification and fixed comparison-digest
gate before output. The accepted comparison-only CSV and weekday CSV pins
remain unchanged. Use `--comparison-only` for the former. Default ZIP mode,
the November capsule, publication and measurement semantics are unchanged.

#### Rebuild the December dated atlas itself from a local capsule

With the separately verified local December capsule above (not a public download),
rebuild the historical-hosted **candidate** locally without its original ZIP:

```sh
python -m tools.m1_30_source_capsule replay dec08-source.xz.b64 dec08-atlas \
  --original-sha256 c2987debc6b81e61b4cbddb37c7d670b9e2e38eaf183e51d5d05e316f80d64e3 \
  --capsule-sha256 d073af418e7f6674926c6dad82dee23aecd82fa49739c6095d5ebd74fbe5f22e \
  --source-feedback --historical-edition
```

Use a new directory, then open `dec08-atlas/index.html`. The two replay-only flags
select the same renderer options as the original ZIP historical candidate; the
existing default replay is unchanged. The source verifier rejects synthetic
historical editions and mismatched pins. The archived-source CI requires byte
parity for the historical HTML and manifest against its original-ZIP build;
its temporary capsule is not uploaded. The manifest still says
`HOSTED_EDITION_CANDIDATE_NOT_PUBLISHED`; a local rebuild is not a Pages release,
a new browser acceptance or a recovery of the original ZIP or its browser receipt.
