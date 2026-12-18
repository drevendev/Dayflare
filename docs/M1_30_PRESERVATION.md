# Preserve a real 30-title EN/RU atlas outside expiring CI artifacts

Issue #12. **Offline, unpublished evidence preservation; not an accepted or deployed release.** This is a separate 30-editorially-selected-title, 35-day source snapshot, not an update to the independently accepted 20-title archive under `gh-pages/m1/`. No Pages write, privileged token, source re-query, live freshness assertion, lifecycle classification, or historical page-ID continuity is introduced.

## Reproduce from a successful Actions run

For this historical 17 November run the original Actions artifact has expired.
Use the following full-archive recipe only if you already have the separately
saved **original** `m1-30-local-pageviews-*` ZIP (not an HTML-only download).
Otherwise [rebuild the retained partial-source bundle](#reproducible-self-contained-partial-source-bundle-from-retained-git-bytes).

With the saved original, run:

```sh
python -m unittest tests.test_m1_30_archive -v
python -m tools.m1_30_archive /path/to/original-actions.zip /path/to/NEW-preserved-30.zip
sha256sum /path/to/NEW-preserved-30.zip
```

The destination must not exist. The output is a deterministic, ZIP-contained snapshot of the original source files, decoded Wikimedia API bodies, 30 candidate histories, gate/seed/identity receipts, static offline HTML, browser screenshots and verification receipts. Its additional `archive-manifest.json` binds every original member by SHA-256, with source commit, dataset ID, observation window and exact HTML checksum. The ZIP and its independently recorded digest can be stored in a durable, separately reviewed release; **creating the ZIP does not persist it in GitHub or change public Pages**. A later release acceptance must independently pin the ZIP digest, perform consumer/rights review and preserve the last accepted 20-title release.

The exporter rejects absent, modified or duplicate raw sources, altered daily counts, mismatched candidate, versioned stage, identity/HTML/browser pins, missing 35-day windows or subjects, 320/390/1280 screenshot failures, unsafe ZIP paths, source size excess and overwriting existing output. It reads no secrets and uses no network.

## Rebuild the atlas using the current renderer, without another API request

The original Actions ZIP contains the older rendered HTML and browser receipts.
To apply later UI fixes to the **same 30 measured histories**, validate the original
ZIP against its independently reviewed SHA-256 and replay the original source
bundle into a **new** local directory. The command checks the archived receipts,
extracts only the 33 source files (candidate, seeds, source receipt and 30 raw
bodies), and runs the current source verifier and renderer. No network calls,
date advancement, release or publication are performed.

```sh
python -m tools.m1_30_replay /path/to/original-actions.zip /path/to/NEW-preview \
  --expected-sha256 <independently-reviewed-original-ZIP-sha256>
python -m unittest discover -s tests -p 'test_m1_30_replay.py' -v
# Open NEW-preview/index.html; inspect NEW-preview/preview-manifest.json.
# Fresh browser acceptance (requires Playwright Chromium):
python tests/m1/browser_30_source_artifact.py /path/to/NEW-preview /path/to/NEW-browser
```

For a **new** separately reviewed local edition with a repository feedback link,
append `--source-feedback` to the replay command and use a new destination.
Omitting the flag preserves the compatible renderer output. The opt-in changes
only the HTML footer and its new HTML hash; the original ZIP, candidate, dates,
dataset, source seed and observation counts are unchanged. Retain the flag
choice and newly generated manifest in the review handoff. For full interaction
acceptance, run the browser command above with `--source-zip` pointing to the
same original ZIP and `--expected-sha256` set to its independent pin. Inspect
the feedback link's destination and keyboard focus at 320/390/1280 px as part
of the new edition's visual review; add `--require-source-feedback` to enforce
the footer and retain all six focused screenshots (with and without JavaScript).
The existing archived-source replay workflow builds both variants twice, checks
that the opted-in edition differs only by its footer and HTML digest, and runs
the source-bound interaction and keyboard checks before separate artifact
retention. Neither output is a hosted publication.

For a separate historical-hosted **candidate**, use both `--source-feedback`
and `--historical-edition` with a new destination. This reuses the established
renderer mode, rejects synthetic sources and changes only four historical-copy
strings relative to the feedback preview. Its manifest remains
`HOSTED_EDITION_CANDIDATE_NOT_PUBLISHED`. The archived replay workflow checks two
identical builds, exact copy/manifest parity, the full real-source HTTP visitor
flow, and retains this candidate separately. To repeat the browser check, pass
both `--require-source-feedback` and `--historical-edition` to the browser
command, with the original ZIP and its independent pin. A later exact-head
review, separate authorized release and anonymous HTTPS verification are still
required; do not overwrite or relabel either accepted local preview.

The old screenshot/HTML hash is retained in the printed replay receipt **only
as source provenance**, not acceptance of the newly generated HTML. The new
preview manifest pins the regenerated HTML and the unchanged candidate/seed,
dataset and historical retrieval date. The original ZIP remains untouched.
An incorrect external pin, corrupt source member, unexpected source file or
existing output fails closed. This command accepts the original Actions ZIP,
not the separately preserved or partial Git-retained archive. A subsequent
review must test the new HTML and retain its own browser receipt; neither the
replay nor a successful local browser check is a deployment.

## Actual source verification (2026-11-17)

At commit `62a50e564ed0dd55dacb66f5de9a5970e17121a9`, real [workflow #44046865069](https://github.com/drevendev/Dayflare/actions/runs/44046865069) produced artifact #14312401439 (expired 2026-12-17; absent from the run's artifact listing on 18 December 2026 UTC). Independently reproduced locally from those archived source bytes:

- Dataset ID `run-20261117-083055-361cff6a3eb7`, candidate SHA-256 `8c2c164d6bc35ca22786efba3a3581e76290a68de3a1006928acd79013c912f1`.
- EN and RU Wikipedia: 3 selected pages × 5 subjects × 2 editions = **30 complete title histories**, 1,050 exact daily observations over 2026-10-11–2026-11-14 UTC.
- HTML SHA-256 `0262703952c5f8d1c70781c60f054ebfdbc048c9e602030a3d3e660bcc579c08`; local Chromium evidence includes 320, 390 and 1280 px screenshots.
- Original Actions artifact ZIP SHA-256 `86133de1ed074266b172c1aa682a4cdbbaa01b3799061e78d9f9acb37d00032d`.

The archive reports **source bytes and runtime-reported HTTP transport, not cryptographic proof that Wikimedia served them**. Selection is biased, titles do not prove historic page-ID continuity, and `agent=user` does not verify unique human readers. Every preserved HTML headline must remain marked as a dated local preview until a separate authorized public review and verified Pages deployment.

## Verify a saved preservation ZIP and extract its offline atlas

A consumer can now validate an already-built preserved ZIP without Wikimedia
access or GitHub Actions, then open its *existing* standalone HTML. The exact ZIP
SHA-256 must come from an independent reviewed handoff; an archive's embedded
manifest is not its own trust anchor. The command re-verifies every member,
30 distinct source histories, 35 observed UTC days per title, source/identity
linkage, and all three browser screenshot receipts before writing any HTML:

```sh
python -m unittest discover -s tests -p 'test_m1_30_consume.py' -v
python -m tools.m1_30_consume /path/to/preserved.zip \
  --expected-sha256 0473e8b52f90df70c227e648a06bbae1e833740844dff77f8c28ef1e32e2b0c4 \
  --html-out /path/to/NEW-dayflare-30.html
# Open the new HTML offline. Existing output files are never overwritten.
```

The digest shown is for the **specific 17 November 2026 example** built from
Actions run #44046865069 / artifact #14312401439, not a generic allowlist.
Different future archives require their own independent digest. Invalid pins,
unknown entries, missing/corrupt raw data, forged status, malformed ZIP paths,
or existing destinations fail closed. Extracting the reader does **not** approve
upstream authentication, change the accepted 20-title release, deploy Pages,
or claim the snapshot is live or representative.

## Git-retained original decoded Pageviews bodies (partial preservation)

The immutable `evidence/m1-30-20261117-raw-pages.xz.b64` contains the
**exact decoded HTTP response bytes** of all 30 EN/RU Wikimedia Pageviews requests.
`evidence/m1-30-20261117-source-receipt.xz.b64` retains the **exact original
source receipt** (endpoint, retrieval timestamp, HTTP status, transport-reported
wire size/checksum and per-body checksum). These were extracted from the
validated 2026-11-17 Actions bundle, not reconstructed from normalized counts.
Both capsules are checked against the existing independently pinned
`evidence/m1-30-20261117-candidate.xz.b64`.

From a clean checkout, no network/third-party packages needed:

```sh
python -m unittest tests.test_m1_30_raw_archive -v
python -m tools.m1_30_raw_archive
python -m tools.m1_30_raw_archive --output /tmp/dayflare-new-raw-30 --include-receipt
# Exactly 30 original JSON bodies plus byte-identical original source-receipt.json.
# Omit --include-receipt to restore only 30 original bodies (previous CLI behavior).
# --include-receipt without --output fails closed. The original receipt is validated
# before the destination directory is created, and existing output is never overwritten.
```

The raw capsule is 7,681 bytes of canonical base64 armor (5,760 decoded XZ
bytes), representing 30 original JSON bodies totalling 159,888 bytes.
The original source-receipt armor is 5,053 bytes and restores 17,332 exact
JSON bytes with SHA-256
`c8760da181715ced70e3eed5eb098b0964aebd75867e76beae660726f66c17d6`.
Each body's SHA-256, request date/filter/URL and exact 35 daily values are
cross-checked against both source receipt and the retained candidate. The raw capsule's
decoded JSON manifest is pinned to SHA-256
`9cbed114a098d15ba3e53d9127506b8596954fce2e752de8eab5ee814d7c957d`
and the compressed XZ to
`dcdb125bc3b3d4c65e9e8715a7377e870e3b1bd6dc460c04825c704514f37fd0`.

**Partial only:** these two compact capsules do *not* retain the original
transport-level wire gzip bytes, identity/seed receipts, stage duplications,
320/390/1280 Chromium screenshots, or the full 148-original-file
archive. Actions artifact #14312401439 expired on **2026-12-17**; no durable
full original copy has been verified here. If you have a separately saved
complete ZIP, verify its independent digest under #12. Otherwise use the
[partial-source bundle below](#reproducible-self-contained-partial-source-bundle-from-retained-git-bytes).
This Git-retained subset does not establish provider authenticity, public
release approval, Pages provisioning or LIVE_VERIFIED.


## Reproducible self-contained partial-source bundle from retained Git bytes

The original full 148-member Actions evidence archive is **not required** to
produce this smaller, useful offline snapshot. The Git-retained normalized
candidate, 30 decoded original Pageviews response bodies, original source
receipt and current standalone 30-title reader are sufficient for a **partial**
versioned ZIP with a hash manifest. All source/body/date/filter checks run
before packaging, without network requests. This bundle does **not** retain
wire gzip bytes, identity/seed/staging duplicates or original Chromium
screenshots; it is not a full substitute for the separately preserved complete
source archive. It is neither a new accepted release nor proof of Pages serving.

From a clean repository checkout using Python 3.10+:

~~~sh
python -m unittest tests.test_m1_30_portable_bundle -v
python -m tools.m1_30_portable_bundle --output /tmp/NEW-dayflare-30-partial.zip
sha256sum /tmp/NEW-dayflare-30-partial.zip
# Carry that SHA-256 through independent PR/release review before relying on it.
python -m tools.m1_30_portable_bundle \
  --verify /tmp/NEW-dayflare-30-partial.zip \
  --expected-sha256 YOUR_INDEPENDENTLY_REVIEWED_LOWERCASE_SHA256 \
  --html-out /tmp/NEW-dayflare-30.html
# Open the extracted standalone HTML offline or serve it on localhost.
~~~

The format is `dayflare.m1-30.git-retained-portable.v1`: reproducible ZIP-STORE
entries with fixed timestamps/permissions, a versioned manifest containing the
SHA-256 and byte size of every payload, a fixed explicit partial/unpublished
README, 30 original *decoded* source bodies and the unchanged 76,346-byte
normalized candidate. The verifier requires an independently supplied exact ZIP
hash, rejects changed/missing/extra/unsafe entries and mismatched identities,
dates, filters, counts, source receipts or rendered HTML, and only then extracts
to a **new** path. Existing files are never replaced.

The existing read-only Offline PR validation workflow also builds this bundle
once on Python 3.13, following its full test suite, and uploads it as a **14-day
temporary Actions artifact** for convenient offline inspection. Its digest in
the same workflow log is a reproducibility receipt, **not** independent
approval or a durable download guarantee. Consumer verification requires the
hash to have been established by an independently reviewed handoff. This does
not activate Pages, update the accepted 20-title archive, or assert current
Wikimedia attention. The observation dates remain **11 Oct–14 Nov 2026 UTC**,
retrieved on **17 Nov 2026 UTC**.
