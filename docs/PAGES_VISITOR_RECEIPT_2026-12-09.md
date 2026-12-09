# Public Pages weekday CSV receipt — 9 December 2026

**Evidence type:** source-free summary of the original anonymous hosted HTTPS/Chromium run on 8 December UTC, with separately attributed subsequent maintainer visual and archive inspection. Source verifier #438 has since merged; this is not a new verification run or deployment.

## Published exports

Each UTF-8 file contains 80 rows (ten selected title histories × full seven-day case plus seven matched six-day omissions); 240 scenarios in total, derived from 1,050 previously observed daily title-scoped request counts. The specialist Dec 1 cohort is distinct; the three windows overlap and are not independent samples. Compare six-day totals only with six-day totals. Method `matched-weekday-omission-v1`, source [#436](https://github.com/drevendev/Dayflare/pull/436).

| Public CSV | Observation window UTC | Bytes | SHA-256 of CSV | SHA-256 of source atlas |
| --- | --- | ---: | --- | --- |
| [weekday-10-2026-12-03.csv](https://drevendev.github.io/Dayflare/weekday-10-2026-12-03.csv) | 2026-10-30–2026-12-03 | 20493 | `a82b6f9e32277ff7a63b2f4b5beece81764edee0d964e8bd3db774e5bd7b9e0e` | `9fd5941e1f2d87fb45be55ecfb0a66038e1db3ba721a721a7c6047747392285c` |
| [weekday-10-2026-12-01-signal.csv](https://drevendev.github.io/Dayflare/weekday-10-2026-12-01-signal.csv) | 2026-10-28–2026-12-01 | 21005 | `abe80654c5816323705df5f0c8e0245f27c5251103233527fb9e442f902e4bf8` | `6d93986a15cfed35e3f4e22d0a2903a869e2b4f3d06734d6c884bac16c873ce1` |
| [weekday-10-2026-11-28.csv](https://drevendev.github.io/Dayflare/weekday-10-2026-11-28.csv) | 2026-10-25–2026-11-28 | 20503 | `66007eae65ba6c0c357ce247172865b3d513830efc6f6e2a241e0e6dfeb59d7f` | `179dca0d55b4cdb58cdbd5d3c1f8a01b74f3763889bbad34a3c6f5da0a8e3c63` |

The exact [landed inventory](https://github.com/drevendev/Dayflare/blob/5dc0716d192f510ea805634a96c10267d0a062a3/release-manifest.json) retains the source atlas routes and pins for each CSV.

## Dated production acceptance

- [Release #437](https://github.com/drevendev/Dayflare/pull/437), gh-pages `5dc0716d192f510ea805634a96c10267d0a062a3`; [native deployment 48163370402](https://github.com/drevendev/Dayflare/actions/runs/48163370402). The separate landed local HTTP run 48163371957 does not establish public serving.
- [Original anonymous HTTPS/Chromium job](https://github.com/drevendev/Dayflare/actions/runs/48175077830/job/147862834247), 8 December 2026, 22:20:21–22:21:23 UTC, verifier head `ea95d99627f74666a34f036ace0f7c5d6b1e2e3c`: PASS, 32/32 served assets (2,504,013 bytes per pass), 33 inventory entries including deliberately unfetched .nojekyll, before/after manifest SHA-256 `d62eca3f3ffdebbb2cf305c2a9378ed221a57db391f81c6e79d86d4797d548a4`. Nine no-JavaScript keyboard downloads (three routes × 320/390/1280 px) verified exact bytes, 80 rows per CSV, source pins and windows. Ten earlier browser journey families also executed at all three widths.
- [Artifact 16222744561](https://github.com/drevendev/Dayflare/actions/runs/48175077830/artifacts/16222744561), 10,683,705 bytes, SHA-256 `d93931280b6539cb535881a192126ba3bcfb94096e680b872897be15f29fa7b8`, temporary, sign-in may be required, expires 7 January 2027 at 22:21:23 UTC. The [attributed maintainer handoff](https://github.com/drevendev/Dayflare/pull/438#issuecomment-7534411008) records independent archive readback, 145 members with clean CRCs, all 144 screenshot hashes checked and visual inspection of the three new download-group screenshots. Visible keyboard focus, readable labels, expected specialist-label wrapping without apparent clipping; not an external user study.
- [Source acceptance #438](https://github.com/drevendev/Dayflare/pull/438) merged as `c9cdb703c8a150c6515cf52c826a490cc9af91a1`; [native review 6251495673](https://github.com/drevendev/Dayflare/pull/438#pullrequestreview-6251495673) and [merge handoff](https://github.com/drevendev/Dayflare/pull/438#issuecomment-7535680590). The three subsequent master push workflows 48194807751, 48194807519 and 48194807623 succeeded.

## Boundaries

This is dated production evidence, not a continuous availability or freshness guarantee. These counts are requests, not unique people, importance, causal explanations, verified continuous historical page-ID histories or validated lifecycle labels. Upstream transport provenance is runtime-reported, not independently authenticated. Matched weekday omissions are sensitivity diagnostics, not seasonal controls, forecasts or confidence intervals. D02 remains PARTIAL. This documentation change checked the original native job result, artifact metadata, landed inventory and attributed handoffs; it did not download the archive again or execute new HTTPS/Chromium checks. Older dated files and existing retention holds remain unchanged.
