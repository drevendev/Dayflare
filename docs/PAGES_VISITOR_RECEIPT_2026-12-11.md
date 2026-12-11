# Public Pages Nov 23 weekday diagnostic receipt — 11 December 2026

**Evidence type:** dated summary of the original anonymous hosted HTTPS/Chromium run and the separately attributed later owner-account review. The source verifier #461 is merged; this is not a new verification run or deployment.

## Published report and export

The [19-title report](https://drevendev.github.io/Dayflare/weekday-19-2026-11-23.html) and [UTF-8 CSV](https://drevendev.github.io/Dayflare/weekday-19-2026-11-23.csv) use the historical 20 October–23 November 2026 UTC window: 665 daily title-scoped request counts, 19 selected EN/RU histories, 152 scenarios (19 full seven-day cases and 133 omission cases). Five histories change direction relative to the prior-four-week median and ten relative to the preceding seven-day total under at least one matched weekday omission. Compare six-day totals only with six-day totals. Method `matched-weekday-omission-v1`, source [#459](https://github.com/drevendev/Dayflare/pull/459). Do not combine with the three separate ten-title cohorts documented in the [8 December receipt](PAGES_VISITOR_RECEIPT_2026-12-09.md).

| Immutable route | Bytes | SHA-256 |
| --- | ---: | --- |
| [weekday-19-2026-11-23.html](https://drevendev.github.io/Dayflare/weekday-19-2026-11-23.html) | 23090 | `e42fe4563f750c8eaa11a4ba2105878467beaa8d59120daa110d26d2d0727520` |
| [weekday-19-2026-11-23.csv](https://drevendev.github.io/Dayflare/weekday-19-2026-11-23.csv) | 39861 | `55406d6aeb399adb6d9b240e55ad519662112028d4bc4b0d1eaf63f52eab514d` |
| [Original source atlas](https://drevendev.github.io/Dayflare/dayflare-19-2026-11-23-summary.html) | 329286 | `8045f27d478ee096adac09db35d35f767b45699aaf009483a206d4d617ef1d64` |

The [landed inventory](https://github.com/drevendev/Dayflare/blob/efb50fdde6e05a69d5d8218e98d4f0148e8a7edf/release-manifest.json) preserves the source and diagnostic pins, historical reader routes and the other three weekday CSVs.

## Dated production acceptance

- [Release #460](https://github.com/drevendev/Dayflare/pull/460), gh-pages `efb50fdde6e05a69d5d8218e98d4f0148e8a7edf`; [native deployment 48753828283](https://github.com/drevendev/Dayflare/actions/runs/48753828283) succeeded at 09:25:14 UTC. The separate landed local HTTP job [48753829854](https://github.com/drevendev/Dayflare/actions/runs/48753829854) does not establish public serving.
- [Original anonymous HTTPS/Chromium job](https://github.com/drevendev/Dayflare/actions/runs/48763433805/job/149908969048), 11 December 2026, 10:25:51–10:27:03 UTC, verifier head `d3d2c8a63ffaee436b9f30e883219b9bd7dde41d`: PASS, 35/35 served assets (2,604,838 bytes per pass), 36 inventory entries including deliberately unfetched .nojekyll, identical before/after manifest SHA-256 `f622228f0c94731314b105e341962570a9c6f229878d13d07a8ef3a0c45f4666`. At 320/390/1280 px, keyboard navigation from the root to the report and original history, 19 history links and 133 omission rows, four exact weekday CSV downloads (80/80/152/80 rows) and prior visitor journeys including the one-request lane passed.
- [Artifact 16512040426](https://github.com/drevendev/Dayflare/actions/runs/48763433805/artifacts/16512040426), 11,576,370 bytes, SHA-256 `f092f119c2dea04a50584fc7abb4cf7adebfdaac0e2e09ae3fa894edeaf8696e`, temporary, sign-in may be required, expires 10 January 2027 at 10:27:03 UTC. [Native review 6297232817](https://github.com/drevendev/Dayflare/pull/461#pullrequestreview-6297232817) records a separately performed automated owner-account review (not human user testing): 157 CRC-clean ZIP members, all 126 screenshot digests matched, 12 screenshots visually inspected across all three widths. Narrow view requires vertical scrolling; this is not an exhaustive accessibility audit.
- [Source acceptance #461](https://github.com/drevendev/Dayflare/pull/461) merged as `683b81d7195ee340b5f37111011bc100c5e5322c`; [merge handoff](https://github.com/drevendev/Dayflare/pull/461#issuecomment-7618891850). All three subsequent master push workflows (48773001302, 48773001578, 48773001860) succeeded.

## Boundaries

This is dated production evidence, not a continuous availability or freshness guarantee. These counts are requests, not unique people, importance, causal explanations, verified continuous historical page-ID histories or validated lifecycle labels. Upstream transport provenance is runtime-reported, not independently authenticated. Matched weekday omissions are sensitivity diagnostics, not seasonal controls, forecasts or confidence intervals. D02 remains PARTIAL. This documentation change checked the original native job log, artifact metadata, landed inventory and attributed review/handoff; it did not download the archive again or execute new HTTPS/Chromium checks. Older dated files and existing retention holds remain unchanged.
