# M1 rolling source → local static visitor preview

Issue #18 / #13. A source-verified **local-only** preview now connects the
bounded 35-day retained-body evidence collector to a usable, readable,
JavaScript-free atlas. It does **not** change the public M0 site, validate historical page-ID
continuity, or activate GitHub Pages. The existing M1 CI workflow can now also
collect a fresh **read-only, unpublished** archival candidate daily after its
workflow changes are accepted into `master`; it does not refresh the public site.

After a reviewed EN/RU seed has been collected and verified, run from the
repository root (Python 3.12+):

```sh
python -m tools.rolling_pageview_source verify path/to/source-bundle
python -m tools.rolling_snapshot_preview path/to/source-bundle path/to/new-preview
python -m http.server 8000
# Browse http://localhost:8000/path/to/new-preview/ from the repository root.
python -m unittest discover -s tests -p 'test_rolling_snapshot_preview.py' -v
```

For a newly prepared preview, pass `--source-feedback` (also supported with
`--from-stage`) to include the plain GitHub source and feedback footer link.
The default renderer intentionally keeps historical replay bytes unchanged;
existing accepted HTML/manifest pins remain authoritative. Review and browser-test
new output before publishing it; the option does not deploy anything.

### Inspect a real-source CI atlas without publishing it

The existing [bounded 20-title Wikimedia acquisition workflow](../.github/workflows/m1-curated-rolling-pageviews.yml) runs on listed pull-request file changes, explicit `workflow_dispatch`, or a
daily `06:17 UTC` schedule **on the default branch only**. That schedule is GitHub
Actions product-data collection, **not** an additional ChatGPT worker. It has
**no Pages/branch-write/publication side effect**. If all 20 edition/title histories (700 exact dated observations) pass collection, retained-response verification and source-bound v2 staging, it now exports the **current** immutable stage to `artifacts/m1-curated-preview/`. It independently exports the same stage again, requires byte-identical HTML and preview-manifest files, checks the candidate/pointer/receipt/HTML SHA-256 binding, and checks 20 discoverable cards with 20 linked detail sections. Failure aborts the run; there is no partial or fallback published page.

On a successful run, download the `m1-curated-rolling-<commit>-<attempt>` ZIP artifact from that workflow's **Actions** run (requested retention: **30 days**
for new runs, subject to the repository's configured GitHub Actions retention
limit), then extract it. **The ZIP strips the `artifacts/` prefix.** New builds provide an `index.html` directly at the extracted ZIP root, byte-identical to `m1-curated-preview/index.html` and checked against the `m1-curated-preview/preview-manifest.json` HTML SHA-256. Open `index.html` in a browser without installing dependencies; `START_HERE.txt` also records the observation end, retrieval time, dataset ID and candidate checksum. The previously successful 28 October 2026 artifact (run 40643747842) predates the ZIP-root entrypoint: in *that* archive open `m1-curated-preview/index.html` (not `artifacts/m1-curated-preview/index.html`). Optional: run `python -m http.server` from the extracted root and visit `/index.html`. Each archive also includes reviewed seeds, exact retained decoded source JSON bodies, receipts, a current pointer and immutable source-bound version for independent replay. The second-build comparison copy is deleted after verification and is not uploaded.

**Failed collection diagnostics (not an atlas):** if the collector fails and
creates `artifacts/m1-curated-source.failure.json`, the same read-only job
verifies its canonical schema and original seed SHA-256, confirms that no source
bundle or local stage was produced, and retains **only that JSON** as
`m1-curated-collection-failed-<commit>-<attempt>` (requested **30-day**
Actions retention). Retrieve it from the **failed** Actions run and verify
locally with `python -m tools.rolling_pageview_source verify-failure <receipt>`.
A receipt records the UTC attempt times, seed hash, bounded error category
and HTTP status when known; it does **not** retain arbitrary exception text,
raw responses or incomplete daily histories. It explicitly says
`NOT_PUBLISHED` and `NOT_TOUCHED_BY_COLLECTION`. If the process is killed
before a canonical receipt is committed, or failure occurs outside the
collector, **no diagnostic artifact is guaranteed**; inspect the failed job's
logs. Neither failed run nor receipt updates `current.json`, the preceding
successful artifact or GitHub Pages. Reported upstream status is not
independently authenticated.

**This is a dated, editorially selected local evidence preview**, not the
public Dayflare URL or a continuously updated product. A scheduled run may be
late, skipped or disabled by GitHub; verify each run's actual retrieval and
observation timestamps before treating its ZIP as current. Each completed run
stages to its own ephemeral runner: **there is no durable cross-run `current.json`**
or automatic monotonic publishing decision. If a new retrieval fails, uploading
that run's candidate is skipped; the preceding successful run's artifact remains
untouched until its own retention deadline. This protects previously retained
archival evidence, but is **not** a permanent last-valid website guarantee.
Promotion to `gh-pages` still needs a separately accepted, monotonic, source-
verified publication contract and an authorized Pages configuration. Source receipts report the executing runtime's transport and are not independently signed by Wikimedia. Title-scoped histories do not prove historical continuity of the supplied current numeric page IDs. The HTML labels those limits, observation/retrieval dates, EN/RU edition scope, and exact evidence links. A failed provider response, incomplete window or staging error prevents the artifact rather than treating missing observations as zero; it never replaces the existing public M0 release or `gh-pages`. Human source/rights and identity review, approved publication and actual served-revision/browser checks remain separate gates.

### Rebuild the last accepted local version

A source-aware v2 stage retains its exact verified source bytes under an
immutable digest. An operator can rebuild the same visitor interface **even
after the original acquisition directory is deleted**:

```sh
python -m tools.rolling_pageview_source stage path/to/source-bundle local-stage
python -m tools.rolling_snapshot_preview --from-stage local-stage path/to/new-preview
python -m unittest discover -s tests -p 'test_rolling_snapshot_preview.py' -v
```

The exporter validates `current.json`, the staged candidate/gate report/manifest,
all copied receipt/seed/raw-body members, and their correspondence **at the
recorded retrieval instant**. It requires source-bound v2; candidate-only v1,
missing/corrupt current pointers or altered retained responses fail closed.
It takes the same POSIX advisory lock as the staging writer while verifying
and atomically exporting, so a cooperative refresh cannot select a newer
pointer halfway through the export. The output is a new, non-overwritable
local directory; earlier previews and the stage pointer are never replaced
by this command. This is archival replay, **not a live refresh** or a substitute
for independent Wikimedia transport/source-rights verification.

The preview directory must **not exist**; neither a failed source verification
nor a competing output overwrites earlier previews. The generated directory
contains only `index.html` and `preview-manifest.json`, with the byte-exact HTML
SHA-256 and source-candidate SHA-256. Repeated builds from identical verified
inputs produce identical files. Rendering has no network or external CSS/JS.

The first screen has a working discovery link for every selected title, its
last complete seven-day total, the exact baseline median of the preceding four
seven-day totals, absolute change and approximate baseline-relative change.
With JavaScript, **Exact weekly change** filters that already measured difference
by its mathematical sign: increase (>0), decrease (<0) or no change (=0)
against the four-week median. This is **not** a validated rising/returning/fading
classification. The filter composes with title, edition, subject and ordering,
scopes the exact weekly comparison/CSV, and survives a dataset-bound link.
Old filter links without `af_change` still mean all changes; invalid or repeated
sign parameters fail closed to an explicit warning and unfiltered evidence.
Without JavaScript all original cards, exact daily tables and evidence remain visible.

The **Compare two selected titles** control provides a focused side-by-side
view of any two distinct title-scoped histories in the same 35-day dataset.
It clones the already validated five weekly request totals and signed
median deltas from the full comparison table, with the exact same UTC week
headings; it does not infer entity equivalence between English and Russian
editions or compare populations. Pair selection is keyboard accessible and
independent of discovery filters. Its share link pins the dataset, current
filter state and both selected series keys. Unknown, duplicate, identical
or wrong-version pair parameters fail closed with a recovery warning instead
of silently choosing a different pair. This is progressive enhancement:
without JavaScript the full exact weekly comparison remains available.
The share link points to the current archive location; a local file URL is
not a publicly hosted URL.
Each card also has a deterministic, JavaScript-free **five-week mini bar chart**:
five bars are ordered oldest-to-newest, and each bar starts at zero rather than
truncating the scale to exaggerate small changes. Each bar now displays its
exact UTC **week-start date** (e.g. `04 Oct`), not just an unexplained number
1–5. The accessible chart label states all five complete UTC start/end ranges
and exact request counts; the adjacent **Exact weekly values** link opens the
comparison table with complete dates. All-zero histories produce five empty
bars with explicit zero counts, not a divide-by-zero error. The chart is redundant
visual context, not the only presentation of a metric. Bar height comparisons
across different cards are **not** on a shared vertical scale; only each
card's five-week trajectory is comparable within that card.

Zero baselines display *Unavailable* instead of an invented infinity/epsilon.
A same-window comparison table exposes the five exact weekly values. Topic
sections expose all 35 individual UTC daily observations, exact source URL,
request time and retained decoded-body SHA-256. Native links, skip navigation,
visible keyboard focus, mobile scrolling tables, exact values without color,
and reduced-motion support work without JavaScript.

**Publication gates remain separate.** `verify_bundle` checks retained raw JSON
against the candidate, seed and receipt; the exporter rereads bounded source
bytes and refuses a changed candidate/seed before output. A source bundle can
still self-report its origin, and hashes do not independently prove its HTTPS
provenance or history of the supplied current page ID. Synthetic injected tests
are boldly marked synthetic. All previews are boldly marked **LOCAL / NOT
PUBLISHED**. They are not a verified public URL or a fresh feed. Neither exporter
changes `current.json`, GitHub branches, `site/`, the accepted M0 dataset,
or a Pages deployment. A separate source-rights/identity review, controlled
release promotion and actual browser/HTTP verification are needed before the
rolling preview could become public product data. Source requests measure
request counts, not people, approval or causality; cross-edition rows are not
matched identities or national populations.

## Dataset-bound topic sharing (M1 archive)

Each verified M1 visitor HTML now offers **Share this exact history** on its
topic cards. The URL carries the candidate SHA-256, method version, complete
observation-end date, Wikipedia edition and the observed numeric page ID.
Restoration checks all five fields against the loaded document before focusing
the relevant daily-history heading. Missing/duplicate parameters, a replaced
dataset, an incompatible method/window or a missing page show a visible recovery
message instead of silently opening a different series.

The overview, five-week table, exact daily counts and original source links
remain usable without JavaScript. With JavaScript disabled a targeted share link
shows a clear manual-browsing fallback. The inline, dependency-free restoration
script performs **no network requests, tracking, Wikidata equivalence inference
or live Wikimedia reads**. These are snapshot-bound links, not immutable hosted
permalinks: a later refreshed root can reject an older link unless its archived
HTML is retained separately. No Pages activation or public availability is
claimed from a CI artifact.

### Daily detail history plot (source-derived, no JavaScript)

Each topic detail now draws one bounded zero-origin line chart from its own
35 verified daily request counts, oldest to newest. The caption and accessible
SVG description give the exact observation dates and maximum; the original
35-row date/value table remains the authoritative non-visual alternative.
Every topic has its **own vertical scale**, so line heights are not a valid
cross-title volume comparison. Observed zeros remain zero; missing or malformed
source histories never create a successful preview. No metric, method version,
Wikipedia retrieval, historical page-ID continuity or Pages publication changes.

### Aligned daily comparison (progressive enhancement)

With JavaScript enabled, selecting two different histories in **Compare two selected titles** now draws two 35-day zero-origin SVG plots using one **shared** vertical request-count maximum and identical UTC dates. This is deliberately different from the individual topic mini-plots, which use separate scales. The pair view checks every exact daily date/count against each selected row's five weekly totals and signed median delta *before* drawing; a corrupt or incomplete source table produces an accessible unavailable message, never a plausible replacement chart. All-zero pairs remain zero at the baseline, and BigInt-normalized plotting avoids unsafe integer conversion. The full exact weekly comparison and individual 35-day evidence tables remain available with JavaScript disabled. Chart colors never convey the only information; titles, editions, zero/maximum scale and exact tabular values are provided in text. The plots do not infer cross-edition entity identity, causation or lifecycle classification. Implementation and test scope: #226. This is locally generated code, not evidence of live Pages deployment.
