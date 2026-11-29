# Pages HTTP readback — 29 November 2026

**Evidence type:** dated maintainer-reported observation, transcribed into the repository for DF-372-01; not a fresh request by this documentation PR, an original curl transcript, or a production browser receipt.

Before 07:35:11 UTC on 29 November 2026, after [native Pages deployment](https://github.com/drevendev/Dayflare/actions/runs/46237785859) of [gh-pages d4a004954ec4fbf7ad82bd4293d96f7155a8fddd](https://github.com/drevendev/Dayflare/commit/d4a004954ec4fbf7ad82bd4293d96f7155a8fddd), a maintainer used anonymous curl with normal TLS and no login at `https://drevendev.github.io/Dayflare/`. All five response bodies returned HTTP 200 and their SHA-256 digests matched the corresponding entries in the [landed release inventory](https://github.com/drevendev/Dayflare/blob/d4a004954ec4fbf7ad82bd4293d96f7155a8fddd/release-manifest.json#L1). The root URL serves index.html.

| Requested path (relative to /Dayflare/) | HTTP | Observed body SHA-256 |
| --- | --- | --- |
| (root; index.html) | 200 | `aff886b714831be9388c14b29f4928ca685f8d0a4b54baa9fccaa2086ea12f5c` |
| styles.css | 200 | `ef9924a9987c3c30f0fa0a857228debb395d395fdaf97370bc77b34491d7b470` |
| dayflare-10-2026-11-24.html | 200 | `d10a88e60547cdcd5f7c2dec0068ea0cde12e4b25a7ae6bae6d438406bf4f521` |
| dayflare-19-2026-11-23-v2.html | 200 | `45b96340b06b9fd07f3351cb47806e259dde7603e88d69e10d3b1ec88299e33b` |
| dayflare-19-2026-11-23-summary.html | 200 | `8045f27d478ee096adac09db35d35f767b45699aaf009483a206d4d617ef1d64` |

The observed root contained `href="dayflare-10-2026-11-24.html"`. This is evidence of a static entry link, not of clicking it. All five reported digests were checked against the exact landed inventory during the documentation repair.

**Evidence boundaries:** the worker's [original deployment handoff](https://github.com/drevendev/Dayflare/pull/371#issuecomment-7252460830) reported a DNS failure in its own environment, so that worker did not verify public HTTP. The separate maintainer observation above does not erase that failure. The [exact landed post-merge Chromium job](https://github.com/drevendev/Dayflare/actions/runs/46237786330/job/141267541581) tested navigation, filters, CSV, comparison/share and mobile layout under local HTTP, not public HTTPS.

**Production visitor-flow: NOT_RUN for this revision.** Anonymous browser navigation, keyboard/mobile interaction and share restoration on the public site remain open under [#12](https://github.com/drevendev/Dayflare/issues/12). This historical receipt is not a current reachability guarantee, authentication of upstream source transport, or an independent external user study. No raw provider bodies, private records or credentials are included.
