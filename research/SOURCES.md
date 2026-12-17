# Source and Evidence Register

Only sources that currently constrain a Dayflare decision or queued research question
belong here. A link is not itself a finding.

| Source | Reviewed | Evidence class/use | Current constraint |
| --- | --- | --- | --- |
| https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/reference/page-views.html | 2026-09-24 | Primary documentation | Defines the Pageviews endpoint shape exercised by the successful D01 GitHub Actions probe. |
| https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/access-policy.html | 2026-09-24 | Primary documentation | Client identification/rate guidance applies; API-data licensing must not be generalized to article text/images. |
| https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/concepts/page-views.html | 2026-09-24 | Primary documentation | Request-count semantics, redirect caveats, and automated-traffic categories constrain comparisons. |
| https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/troubleshooting.html | 2026-09-24 | Primary documentation | Missing values, data lag, omitted zeros, and ambiguous 404 behavior prevent naive zero-filling. |
| https://www.mediawiki.org/wiki/Help:Page_ID | 2026-09-27 | Primary documentation | Page IDs are wiki-local and stable across moves; this page says restore attempts to reclaim the historical ID. That restore statement conflicts with `Manual:Page_undeletion` and is not silently preferred. |
| https://www.mediawiki.org/wiki/Manual:Page_table | 2026-09-27 | Primary documentation | `page_id` is preserved across moves but may change across deletion/restoration; restored pages attempt to reclaim the old ID. Used with the explicit undelete-doc conflict in F-D03-004. |
| https://www.mediawiki.org/wiki/Manual:Page_moving | 2026-09-26 | Primary documentation | Moves preserve the moved page identity while titles change. |
| https://www.mediawiki.org/wiki/Manual:Page_undeletion | 2026-09-27 | Primary documentation | Describes undeletion as creating a new page row with a new `page_id`; this conflicts with `Help:Page_ID` / `Manual:Page_table` language about reclaiming the historical ID. Dayflare records the conflict and preserves a continuity boundary. |
| https://www.mediawiki.org/wiki/Help:Redirects | 2026-09-26 | Primary documentation | Redirects remain distinct local pages and are modeled as explicit edges. |
| https://www.wikidata.org/wiki/Help:Sitelinks | 2026-09-26 | Primary documentation | Sitelinks provide mapping evidence without replacing local page identity. |
| https://www.wikidata.org/wiki/Help:Merge | 2026-09-26 | Primary documentation | Item merges can redirect obsolete QIDs; historical observed identifiers must remain preserved. |
| https://www.wikidata.org/wiki/Help:Redirects | 2026-09-26 | Primary documentation | Resolved QIDs may differ from historically observed QIDs; both are retained. |
| https://pageviews.wmcloud.org/topviews/ | 2026-09-24 | Existing product/reference | D04 must compare tasks directly; its existence prevents unsupported novelty claims. |
| https://github.com/drevendev/Dayflare/issues/1 | 2026-09-24 | Owner/project bootstrap anchor | Product purpose, D01-D08 queue, measurement boundaries, and initial acceptance gates. |
| https://github.com/drevendev/Dayflare/issues/1#issuecomment-5815917784 | 2026-09-24 | Durable project evidence | D01 chat-runtime probe failed to produce a sample; this is not source-zero evidence. |
| https://github.com/drevendev/Dayflare/issues/1#issuecomment-5816960976 | 2026-09-24 | Durable project evidence | D02 method structure and synthetic counterexamples; thresholds remain unfrozen. |
| https://github.com/drevendev/Dayflare/actions/runs/36582733388 | 2026-09-29 | Target-runtime evidence | Successful D01 GitHub Actions run on `c3158250a17f180991ca45a3bf8a1709d7999ba8`; artifact 11039818338 and its digest anchor the raw probe evidence. |
| https://wikitech.wikimedia.org/wiki/Data_Platform/Data_Lake/Traffic/Pageview_Trending_Relative | 2026-12-16 | Primary technical documentation; runtime not independently tested | Relative-to-own-history trending is already documented in production; hourly sliding windows, volume gates and fallback semantics must not be copied into weekly D02. |
| https://meta.wikimedia.org/wiki/Pageviews_Analysis | 2026-12-16 | Primary tool documentation | Exact-date comparisons, edition comparison and exports are existing baseline capabilities. |
| https://pageviews.wmcloud.org/url_structure | 2026-12-16 | Primary tool documentation | Explicit dates, access, agent and redirect controls are baseline behavior. |
| https://pageviews.wmcloud.org/faq | 2026-12-16 | Primary tool documentation | Recent-day gaps and automated traffic are possible; avoid zero or unique-person inference. |

## Evidence rules

- Primary sources are preferred for provider semantics and limits.
- Every dated provider claim must be refreshed before it becomes a long-lived
  engineering assumption.
- Established, reasoned, assumed, and unknown claims stay distinguishable.
- A source conflict is recorded rather than silently resolved by preference.
- No copyrighted article text is imported merely because a source is reachable.
