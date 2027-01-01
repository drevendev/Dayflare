# How sensitive is the weekly change to its baseline?

The atlas reports the latest seven-day count minus the median of the preceding
four complete seven-day counts. A small change can depend on the baseline choice.
This **separate historical diagnostic** checks that dependence without changing the atlas,
its original CSVs, filters or lifecycle definitions.

Read the [19-title report online](https://drevendev.github.io/Dayflare/sensitivity-19-2026-11-23.html) or the [10-title report online](https://drevendev.github.io/Dayflare/sensitivity-10-2026-11-24.html). The ten-title report covers the 24 November edition, not the 26 November refresh. The two immutable reports were published in [#379](https://github.com/drevendev/Dayflare/pull/379); see the dated publication evidence in the [README](../README.md#public-hosting--verified-dated-atlas).

For sorted prior totals a ≤ b ≤ c ≤ d and latest total L, omitting one prior
week gives four three-week medians: b or c (twice each). The possible deltas
are L−c and L−b. Different signs, including zero at one endpoint, mean
direction-sensitive. The alternative mean delta is L−(a+b+c+d)/4.

| Dated panel | Direction-sensitive | Mean vs median direction differs |
| --- | ---: | ---: |
| 10 histories, 21 Oct–24 Nov 2026 UTC | 0/10 | 0/10 |
| 19 histories, 20 Oct–23 Nov 2026 UTC | 4/19 | 2/19 |

| Example in the 19-history panel | Original median delta | Omit-one delta range | Mean delta |
| --- | ---: | ---: | ---: |
| Zoetrope (EN) | −35.5 | −94 to +23 | −154.5 |
| Цианотипия (RU) | −0.5 | −17 to +16 | +0.75 |
| Маятник Фуко (RU) | +2.5 | −29 to +34 | −4.75 |
| Подводный хоккей (RU) | +2 | −2 to +6 | +2.5 |

For example, the four prior weekly totals for underwater hockey are 44, 22,
38, 30, and the latest is 36. The prior median is 34, but leaving one week
out can give a negative or positive change.

From the repository root, using Python 3.12+:

```sh
python -m tools.m1_baseline_sensitivity 19
python -m tools.m1_baseline_sensitivity 10
python -m unittest discover -s tests -p 'test_m1_baseline_sensitivity.py' -v
```

For a readable standalone HTML report (no JavaScript, no server, no requests during
generation), save the output and open it in your browser:

```sh
python -m tools.m1_baseline_reader 19 > sensitivity-19.html
python -m tools.m1_baseline_reader 10 > sensitivity-10.html
```

Direction-sensitive cards appear first, with exact omit-one delta bounds and
the alternative mean delta. The links point to the original dated online title
histories; the report itself works offline. It is a separate diagnostic reader,
not itself a Pages deployment when generated locally, and it does not change the original JSON output.

The JSON reports contain the diagnostic version, input CSV SHA-256, exact dates,
local page identities, integer bounds and exact rational mean deltas (e.g. 3/4).
Only the two pinned accepted CSVs are supported; altered inputs fail closed.
The diagnostic function returns unavailable for missing or invalid weeks.
The panels are separate, not a pooled ranking. These are selected title-scoped
requests, not people or authenticated upstream continuity. This range is not a
confidence interval, significance test or forecast. D02 remains partial;
no rising/returning/fading threshold is validated by this diagnostic.

Evidence: [D02 evaluation, 29 November](https://github.com/drevendev/Dayflare/issues/14#issuecomment-7250651388);
[19-history CSV](../downloads/dayflare-19-2026-11-23-weekly-signals.csv),
[10-history CSV](../downloads/dayflare-10-2026-11-24-weekly-signals.csv).

## Separate matched-weekday omission diagnostic (28 November panel)

Unlike omitting a prior week, this diagnostic removes the same UTC weekday from all
five weeks, then recomputes the median and adjacent-week deltas using six-day totals.
The canonical seven-day metrics are unchanged; zero is a distinct direction. The
[bounded experiment](https://github.com/drevendev/Dayflare/issues/14#issuecomment-7326538471)
found three of ten median directions and two of ten adjacent directions sensitive.

Save the exact [Git-retained Nov 28 reader](https://raw.githubusercontent.com/drevendev/Dayflare/3480efdf5923f8db03ce26be80d57290dd82b7aa/dayflare-10-2026-11-28.html)
as `nov28.html`. Run from the repository root:

```sh
python -m tools.m1_weekday_sensitivity nov28.html > weekday.json
python -m tools.m1_weekday_sensitivity nov28.html --html > weekday.html
python -m unittest discover -s tests -p 'test_m1_weekday_sensitivity.py' -v
```

Open `weekday.html` locally. The tool verifies the accepted HTML SHA-256, exact
local IDs and contiguous dates before computing. Each report includes all seven
omissions, original deltas, exact bounds and links to the dated title histories.
No network requests during generation, no new observation or upstream authentication.
The ranges are not confidence intervals, seasonal validation or lifecycle labels.
The report labels the dated historical scope identically offline and online and marks
Russian and English title text with its language for assistive technology. The
surrounding interface and edition suffix remain English. Local generation is not
a Pages publication; D02 remains partial.

## Low-volume matched-weekday diagnostic (1 December specialist panel)

Use the same method on the separate [1 December specialist atlas](https://drevendev.github.io/Dayflare/dayflare-10-2026-12-01-signal.html), with 10 exact title-scoped histories and 350 dated observations (28 October–1 December UTC).
The panel starts on Wednesday, not Sunday; the diagnostic derives all omission labels from the observation date.
The reader additionally displays the latest seven-day count and prior four-week median to put changes at small volumes in context.

Save the exact [Git-retained reader](https://raw.githubusercontent.com/drevendev/Dayflare/6a65a80d31bde7ba644505a91b904ee1c5b94d0a/dayflare-10-2026-12-01-signal.html) as `dec1.html`:

```sh
python -m tools.m1_weekday_sensitivity dec1.html --panel dec1-signal > dec1-weekday.json
python -m tools.m1_weekday_sensitivity dec1.html --panel dec1-signal --html > dec1-weekday.html
python -m unittest discover -s tests -p 'test_m1_dec1_weekday.py' -v
```

Independent arithmetic on the Git-retained panel found 2/10 median-delta directions
and 5/10 adjacent-week directions sensitive to matched-weekday omission. For example,
RU Angband has 73 latest-week requests versus a prior median of 55.5: its original
median delta is +17.5, and the six-day omission bounds are +7 to +21.
RU Crookes radiometer has an original adjacent-week delta of −4, with bounds
−11 to +2. This is a useful warning about directional interpretation, not a
minimum-volume threshold, statistical significance, seasonal model or lifecycle classification.
The sample is selected, not representative, and no new provider observations are made.
Default November 28 CLI behavior and existing dated publication remain unchanged.
The new diagnostic is local output; hosted/browser acceptance and publication are separate.

## Separate quiet/recovery diagnostic (3 December atlas)

Save the exact [Git-retained Dec 3 reader](https://raw.githubusercontent.com/drevendev/Dayflare/754f92338cf12ceb32438a60963ba25beec6682b/dayflare-10-2026-12-03.html) as `dec03.html`.
From the repository root:

```sh
python -m tools.m1_quiet_sensitivity dec03.html --panel dec03 > dec03-quiet.json
python -m tools.m1_quiet_sensitivity dec03.html --panel dec03 --html > dec03-quiet.html
python -m unittest discover -s tests -p 'test_m1_quiet_sensitivity.py' -v
```

Open the HTML locally. The source pin, ten local identities and all 35 UTC days
(30 October–3 December 2026) must match. Independent replay of the retained
350 counts yielded 50 weekly totals: all ten histories meet both experimental
earlier-week floors, but none meet the quiet gate in any of the twelve profiles.
Thus none match the recovery gate. This is a separate dated observation window,
not independent evidence from overlapping same-cohort snapshots, not a population
estimate and not proof that returns never occur. No threshold is validated.
The weekly table shows per-title counts of the 12 experimental profiles passing
each successive gate (earlier activity, quiet, and match). This makes a zero-match
result inspectable without opening the CSV. These are profile counts, not views
or lifecycle labels; the exact four margins remain in the optional CSV.
The report links to the original public title histories, but the diagnostic itself
is local output, not a newly published Pages route.

### Explain individual threshold decisions (CSV)

```sh
python -m tools.m1_quiet_sensitivity dec03.html --panel dec03 --explained-csv > dec03-quiet-explained.csv
```

The same opt-in export supports `--panel dec1-signal` and
`--panel dec06-low-volume` with their own exact pinned source readers.
One row per local title identity and experimental profile (120 rows for each
ten-title panel) records all five seven-day totals, the source URL and SHA-256,
observation dates, profile fractions, match flag and four exact signed margins
in requests. A negative margin fails its constraint; a zero margin fails only
the strict increase constraint. `failed_constraints` lists all failed
inequalities, including downstream inequalities even when an earlier gate fails.
Fractions are exact (for example 3/4), not rounded percentages. The identities
join to the existing JSON rows; display titles are deliberately not repeated
in spreadsheet cells. CSV is UTF-8, deterministic, and separate from the
historical matched-weekday archive's explained CSV. The original HTML and JSON
modes are unchanged and mutually exclusive with this CSV mode. No new source
observations, lifecycle labels, or public deployment follow from this export.

## Broader retained 19-title panel (23 November)

Use the existing Git-retained summary reader directly from the repository root:

```sh
python -m tools.m1_quiet_sensitivity downloads/dayflare-19-2026-11-23-summary.html --panel nov23-niche --html > nov23-quiet.html
python -m tools.m1_quiet_sensitivity downloads/dayflare-19-2026-11-23-summary.html --panel nov23-niche --explained-csv > nov23-quiet.csv
```

This separate panel includes 19 selected EN/RU title histories and 665 daily
request counts (20 October–23 November 2026 UTC). Independent table extraction
reconciles all 95 weekly totals. All 19 pass the lower earlier-activity floor
and 16 pass the higher floor; none passes the quiet gate in any of the twelve
profiles. The 228 CSV rows explain the exact decisions. The lower-volume
exceptions at the higher floor are EN Ski orienteering, RU OpenTTD and RU
Подводный хоккей. The source remains the immutable
[23 November summary reader](https://drevendev.github.io/Dayflare/dayflare-19-2026-11-23-summary.html).
These are selected title-scoped request counts, not unique people or a
representative sample. No new retrieval, lifecycle threshold or hosted
diagnostic is asserted.

For separate local HTTP Chromium acceptance (Playwright installed), run:

```sh
python tests/m1/browser_quiet_reader.py downloads/dayflare-19-2026-11-23-summary.html --panel nov23-niche
```

The existing M1 visitor workflow runs this lane and retains a separate receipt,
HTML, JSON, CSV and screenshots. Acceptance checks the exact 95 weekly totals,
228 CSV rows and all 19 history links at 320/390/1280 px without JavaScript.
A retained candidate is not a deployed diagnostic.

## Matched-weekday sensitivity for the broader 23 November panel

The same immutable 19-title source also supports a separate weekday report.
Generate it from the repository root, without a network request:

```sh
python -m tools.m1_weekday_sensitivity downloads/dayflare-19-2026-11-23-summary.html --panel nov23-niche --html > nov23-weekday.html
python -m tools.m1_weekday_sensitivity downloads/dayflare-19-2026-11-23-summary.html --panel nov23-niche --csv > nov23-weekday.csv
```

Independent arithmetic on all 665 retained daily counts finds **5 of 19**
median-delta directions and **10 of 19** prior-week directions sensitive to
omitting the same UTC weekday from all five weeks. The export has 152 scenarios:
19 original seven-day rows and 133 matched six-day rows. For example, RU
underwater hockey (Подводный хоккей) has 36 latest-week requests against a prior
median of 34; omitting Tuesday gives a six-day median delta of −6.5 and a
prior-week delta of −1, versus original +2 and +6. Zero is a distinct direction.
The reader retains exact title/edition links, volume context and all seven
omission values; this is a selected historical panel, not a significance test,
new observations, a trend label or a published diagnostic.

The existing M1 browser lane exercises the new panel at 320/390/1280 px
with no JavaScript and retains its own candidate HTML, JSON, CSV and receipt.

## Matched-weekday sensitivity — 8 December 30-title historical candidate

This wider selected panel covers 4 November–8 December 2026 UTC: 30 EN/RU
title histories, 1,050 daily request counts. It is an offline historical candidate,
not a public Pages release. Obtain the exact reader using the
[README candidate instructions](../README.md#newer-30-title-historical-candidate-8-december-2026--not-published):
extract the browser-accepted ZIP to a new directory, or rebuild its exact HTML
from the separately pinned original ZIP. The Actions downloads require sign-in
and expire; these are not permanent public downloads.

From the [accepted indexed-report revision](https://github.com/drevendev/Dayflare/tree/b19845ca40b4e3098b21a413e0f4aaf555c34c0c),
use Python 3.12+ and new output filenames. Set `reader` to the actual extracted
or rebuilt HTML path (the example uses the extracted ZIP).

```sh
reader=historical/index.html
printf '%s  %s\n' 48199f08b370542e3c65c19d2342691a776f78e7dd7921fbebc3ab7117b61fb0 "$reader" | sha256sum --check &&
python -m tools.m1_weekday_sensitivity "$reader" --panel dec08 --html > dec08-weekday.html &&
python -m tools.m1_weekday_sensitivity "$reader" --panel dec08 --csv > dec08-weekday.csv
```

Open `dec08-weekday.html` locally. Its index links to the ten histories sensitive
to at least one matched weekday omission and distinguishes prior-week and median
directions. All 30 sections remain available without JavaScript. The CSV has
240 data rows: 30 original seven-day scenarios and 210 matched six-day scenarios.
Compare six-day totals only with six-day totals. Zero is a distinct direction.
The CSV is separate from the 30-row weekly signals export.

The [13 December independent replay](https://github.com/drevendev/Dayflare/issues/12#issuecomment-7679763211)
found 5/30 median directions and 7/30 prior-week directions sensitive, with
two histories in both sets. Its CSV SHA-256 was
`718ca418ec1a2190450d7aa752a6a97b4d264603859b13179c7135069e72176b`.
The [indexed HTML change](https://github.com/drevendev/Dayflare/pull/485) preserves
the calculations and CSV. Separate browser acceptance of the new report is
NOT_RUN; local generation is not publication. No new Wikimedia requests,
representative coverage, lifecycle labels, forecast or confidence interval.

## Quiet/recovery diagnostic for the 8 December 30-title historical candidate

Use the same exact accepted `historical/index.html` and SHA-256 pin described
in the Dec 8 weekday quickstart above. From the repository root:

```sh
python -m tools.m1_quiet_sensitivity historical/index.html --panel dec08 --html > dec08-quiet.html
python -m tools.m1_quiet_sensitivity historical/index.html --panel dec08 --explained-csv > dec08-quiet-explained.csv
python -m unittest discover -s tests -p 'test_m1_quiet_sensitivity.py' -v
```

The report is local output, not a hosted edition. An independent replay of the
accepted HTML (4 November–8 December 2026 UTC, 30 title histories and 1,050
daily counts) yields 150 weekly totals. All 30 meet both earlier-activity
floors. Only RU Cinema (Кинематограф) passes the quiet gate in four of the
twelve profiles, and none pass recovery. Its weekly totals are
1,102, 1,851, 939, 943 and 1,061. The earlier reference is 1,476.5;
at the 3/4 quiet and recovery fractions the ceiling/floor is 1,107.375.
The latest week exceeds the two quiet weeks but misses the recovery floor by
46.375 requests. The explained CSV has 360 title/profile rows, with exact
rational margins and stable edition-qualified title keys.

The panel is selected and historical; this is neither a new Wikimedia
retrieval nor a validated lifecycle threshold, causal finding, identity
continuity claim or estimate of unique readers. Existing panels and their
published bytes stay unchanged. D02 remains partial.

### Does the quiet/recovery decision survive a matched weekday omission?

Use the same pinned Dec 8 reader and Python 3.12+. From the [accepted mobile-table revision](https://github.com/drevendev/Dayflare/tree/f745dcba052b59e1e9b96f9a1af7ec77525ce4b3), set the reader to the extracted or rebuilt HTML path and choose new output filenames. Verify the input before generating both reports:

```sh
reader=historical/index.html
printf '%s  %s\n' 48199f08b370542e3c65c19d2342691a776f78e7dd7921fbebc3ab7117b61fb0 "$reader" | sha256sum --check &&
python -m tools.m1_quiet_sensitivity "$reader" --panel dec08 --weekday-explained-csv > dec08-quiet-weekday.csv &&
python -m tools.m1_quiet_sensitivity "$reader" --panel dec08 --weekday-html > dec08-quiet-switches.html
```

This separate CSV has 2,880 scenarios (30 histories × 12 profiles × eight
variants). Each contains exact weekly totals, four signed margins, full-week
decision and whether the decision changed. Six-day scenarios omit the same
actual UTC weekday in each of the five weeks and scale the earlier-activity
floor by 6/7; never compare a six-day total with a seven-day threshold.
The window starts Wednesday; labels follow the dates, not array positions.

On the exact accepted Dec 8 reader, RU Cinema (Кинематограф) alone changes
its decision: omitting Monday or Tuesday makes two profiles match (quiet and
recovery fractions both 3/4, floors 20 or 100). All full-week decisions remain
non-matches. Monday's six-day totals are 942, 1,282, 791, 819, 920; the
recovery margin is +86 requests. Tuesday's recovery margin is +41 requests.
Both are hypothetical six-day variants, not changes to the observed full week. These
four switches are sensitivity to a hypothetical omission, not observed
returns, probabilities, confidence intervals, evidence of causation or a
validated lifecycle label. The source remains an unpublished dated artifact;
no additional provider requests or public diagnostic are implied.

The [15 December independent replay](https://github.com/drevendev/Dayflare/issues/14#issuecomment-7723247578) reproduced the CSV and the current renderer slice twice, not the full integrated CLI. The reference outputs were 1,067,088-byte CSV and 5,363-byte HTML. Compare your generated files with those reference digests before using them:

```sh
printf '%s  %s\n' \
  c76d90e51d1b832418b64843214a5116dd9c8c2a6301d478a3b952eb5dcf7481 dec08-quiet-weekday.csv \
  af27f9d2aef38b9456b9493b7ce84ab83d3e02d86b511d428104a866537660f5 dec08-quiet-switches.html | sha256sum --check
```

A mismatch is not accepted reproduction. The [real-reader QA receipt](https://github.com/drevendev/Dayflare/issues/14#issuecomment-7724515695) records static table/data checks and a local browser-policy denial; real Dec 8 visual acceptance remains NOT_RUN (VISUAL_NOT_VERIFIED). The synthetic browser tests in #492 are not that real-reader acceptance.

Open the verified HTML locally. Each changed scenario shows the edition-qualified
title, actual omitted weekday, original and scaled activity floors, both
decisions, all five counts in each variant and all four exact signed margins.
A zero-switch panel explicitly says no decision changed. The CSV remains the
complete scenario record; the new report is not a public Pages route.


## Weekday sensitivity for the 14 December 20-title atlas

Save the [immutable dated reader](https://drevendev.github.io/Dayflare/m1/archives/906fc915646ad66eff2c05e46ef01ef2ee29e95d40d72a4d90dc7d5e0c23ce81/index.html)
as `dec14-atlas.html` (save the original response bytes, not a browser-rewritten
DOM). This is the separately accepted [20 December public visitor evidence](https://github.com/drevendev/Dayflare/pull/521#pullrequestreview-6427373713).
Use Python 3.12+ from the repository root and new output filenames:

```sh
reader=dec14-atlas.html
printf '%s  %s\n' 297688ba0c1efc01b08eb1e42ed139a1ca38604eee1671e87a1fb1a11d682b35 "$reader" | sha256sum --check &&
python -m tools.m1_weekday_sensitivity "$reader" --panel dec14 --html > dec14-weekday.html &&
python -m tools.m1_weekday_sensitivity "$reader" --panel dec14 --csv > dec14-weekday.csv
```

Open the HTML locally. The diagnostic includes an index of sensitive histories,
all 20 exact tables and links to their immutable source details. The CSV has
160 data rows (20 full-week and 140 matched six-day scenarios). The source is
10 November–14 December 2026 UTC, 20 selected title histories, 700 daily counts.
An independent calculation on all retained daily rows found 5/20 median
directions and 5/20 prior-week directions sensitive (eight distinct histories).
EN Music and RU Cinema are in both sets. EN Chess and RU Шахматы retain positive
directions under every matched omission. EN Music changes from +277.5 requests
vs the four-week median to −109 when omitting Tuesday; vs its preceding week
the full-week change is −70, becoming +165 when omitting Friday.

These are hypothetical omissions within the same historical window, not new
observations, independent samples, a forecast, seasonal correction, confidence
interval, or lifecycle classification. Compare six-day totals only with other
six-day totals; zero is a distinct direction. Source requests are not people.
The diagnostic itself is local output, not a hosted report. No new Wikimedia
requests or changes to the immutable published atlas are required.

## Quiet/recovery sensitivity for the 14 December 20-title atlas

Use the same immutable `dec14-atlas.html` and SHA-256 pin described in the
preceding weekday quickstart. From the repository root, choose new output
filenames:

```sh
python -m tools.m1_quiet_sensitivity dec14-atlas.html --panel dec14 --html > dec14-quiet.html
python -m tools.m1_quiet_sensitivity dec14-atlas.html --panel dec14 --explained-csv > dec14-quiet-explained.csv
python -m unittest discover -s tests -p 'test_m1_quiet_sensitivity.py' -v
```

Open the HTML locally. The report links to exact dated histories and explains
quiet-but-not-recovered cases. The CSV contains 240 title/profile decisions
(20 histories × 12 hypothetical profiles), with exact signed rational margins.

An independent calculation on the 700 retained daily rows (10 November–14
December 2026 UTC) found that all 20 selected histories met both activity
floors, and **none matched a recovery profile**. Only RU Cinema
(Кинематограф, local key `detail-ru-wikipedia-1200`) met the quiet gate in
four profiles. Its five weekly totals are 1,518 / 1,293 / 952 / 1,032 / 1,025.
For the 3/4 quiet and recovery fractions, the earlier mean is 1,405.5 and
the ceiling/floor is 1,054.125: the quiet margin is +22.125, but the signed
strict-increase margin is −7 (eight additional integer requests would be
needed to pass that condition), and the recovery-floor margin is −29.125.
Equality also fails strict increase.

This is a selected historical panel, not a measured return, validated lifecycle
threshold, forecast, cause, or estimate of unique people. No new provider
requests, published report, or change to the original atlas are implied. The
matched-weekday quiet decision export remains Dec 8 only; this Dec 14 increment
evaluates the original complete seven-day weeks.


## Weekday sensitivity for the 25 December staged 20-title atlas

This separately dated reader covers 21 November–25 December 2026 UTC: 700
daily title-scoped request counts across 20 selected EN/RU histories. The
reader was accepted in staging, not published. See the [staged acceptance
receipt](https://github.com/drevendev/Dayflare/issues/12#issuecomment-8163183614)
and [merged diagnostic #571](https://github.com/drevendev/Dayflare/pull/571).

Download the [original staged overlay ZIP](https://github.com/drevendev/Dayflare/actions/runs/52357296076/artifacts/18074669196)
as `dec25-overlay.zip` (GitHub sign-in required; provider lists expiry
27 January 2027 at 18:24:51 UTC, checked 29 December 2026). If it is unavailable,
use only a previously retained copy matching the digest below; do not
substitute a newer reader or an earlier public atlas. From the current repository
root (the [accepted method revision](https://github.com/drevendev/Dayflare/tree/0b7394d43d6823d777a2d6624c8da0cc0f68a0f6)
remains the calculation and renderer baseline), with Python 3.12+, unzip and
sha256sum, choose a fresh output directory and unused filenames. The optional
`--output` writes complete UTF-8 bytes atomically without replacing an existing
file; the filesystem must support same-directory hard links. The original
stdout interface remains available. Verify the ZIP and extract only the exact
dated HTML member:

```sh
set -e
set -C
printf '%s  %s\n' c964f02f2ba50f9b290bdcfd8dfa5c32904a2324b02389c93b0371011867a83e dec25-overlay.zip | sha256sum --check
unzip -p dec25-overlay.zip m1-pages-stage/m1/archives/b9ec01d5cfa4f3a470796019f774b0466293277919d025f218544a7ad30e6e5b/index.html > dec25-atlas.html
printf '%s  %s\n' bb0fec9cc9501b956f30bd0209ce2852b0c64068e6f09436ebae180dc4c82507 dec25-atlas.html | sha256sum --check
python -m tools.m1_weekday_sensitivity dec25-atlas.html --panel dec25 --html --output dec25-weekday.html
python -m tools.m1_weekday_sensitivity dec25-atlas.html --panel dec25 --csv --output dec25-weekday.csv
printf '%s  %s\n' \
  dd8abd25cd67b2c81375177eca14acb9be8afd8854a8a3c6b7c44deb76d00221 dec25-weekday.html \
  3ed28c8fe0a8607f67c2cc20e7e402003e20fcb9c685fa36f7f05a5cf4a688d8 dec25-weekday.csv | sha256sum --check
```

Open the verified HTML locally. The index leads to sensitive histories; the
exact tables show the original seven-day comparison and seven matched
six-day omissions. The CSV contains 160 data rows (20 observed scenarios,
140 hypothetical omissions). Median-change direction is sensitive for
English Football and Cinema (2/20); preceding-week direction is sensitive
for those two and English Black hole (3/20). For Football, the observed
median change is −51 requests and preceding-week change +13; the hypothetical
six-day deltas range from −304 to +229.5 and −341 to +259 respectively.
The source link identifies the staged artifact, not a hosted topic URL.

The output hashes above were reproduced from the exact retained 341,333-byte
reader and the merged exporter. They identify local output, not a published
diagnostic. No new Wikimedia requests, unique-reader estimates, causal
explanations, forecasts, or lifecycle labels are implied. Compare six-day
totals only with six-day totals; zero is a distinct direction.


## One-request sensitivity for the 25 December staged 20-title atlas

Use the exact `dec25-atlas.html` obtained and checked in the preceding
[staged weekday quickstart](#weekday-sensitivity-for-the-25-december-staged-20-title-atlas).
It is the same 700 daily counts for 21 November–25 December 2026 UTC, not a
second observation. From the current repository root (the renderer bytes are unchanged from the
[accepted accessible-renderer revision](https://github.com/drevendev/Dayflare/tree/c6e84c6f72c27a75603979cba5585567fe5d7ba8)),
use Python 3.12+ and place the checked reader in the working directory.
Choose unused output filenames. The default exporter mode is CSV;
`--html` adds a readable, no-JavaScript report. Use `--output` to write
complete bytes to a new file atomically without replacing an existing path.
A rejected input or failed write leaves no partial final output. The destination
filesystem must support same-directory hard links. Without `--output`, the
existing stdout interface remains available.

```sh
set -e
set -C
printf '%s  %s\n' bb0fec9cc9501b956f30bd0209ce2852b0c64068e6f09436ebae180dc4c82507 dec25-atlas.html | sha256sum --check
python -m tools.m1_one_request_sensitivity dec25-atlas.html --panel dec25 --html --output dec25-one-request.html
python -m tools.m1_one_request_sensitivity dec25-atlas.html --panel dec25 --output dec25-one-request.csv
printf '%s  %s\n' \
  dedbab3b74e47136d1c84c607dfee0bf9b3672395bb8becb1bab25c5678e3340 dec25-one-request.html \
  5ee0b1f7be9cae7b6d37615d9b4a583b739cd3e8984288d35868d6035cedee4d dec25-one-request.csv | sha256sum --check
```

Open the verified HTML locally. Use Tab to reach a title and Enter or Space
to expand its exact scenario table. The report shows observed differences,
minimum and maximum differences and whether the direction changes for each
comparator. The CSV has 220 data rows: 20 observed and 200 hypothetical
single-week adjustments. Each variant adds or subtracts one request from
exactly one of the five weekly totals; it is not assigned to a specific day.
The CSV preserves exact rational values and distinguishes a zero baseline
from an available relative lift.

**Worked example — Football (EN):** the observed weekly totals are
7,188 / 7,132 / 7,000 / 7,004 / 7,017. The four-prior-week median is 7,068,
so the latest-week median delta is −51 and the prior-week delta is +13.
Under one-request perturbations the ranges are −52 to −50 and +12 to +14
respectively. Neither direction switches. Across the 20 selected histories,
neither comparator changes direction. This does not contradict the preceding
matched-weekday diagnostic: omitting a whole weekday changes five weekly
totals and tests a different hypothetical scenario.

The reference HTML digest is from the
[real-reader browser acceptance of #577](https://github.com/drevendev/Dayflare/pull/577#issuecomment-8208491532);
the CSV digest is from the [retained replay of #572](https://github.com/drevendev/Dayflare/pull/572).
A checksum mismatch is not accepted reproduction. The input is a staged
Actions artifact, requiring sign-in and subject to expiry as described above;
neither output is asserted to be hosted. These are arithmetic stress tests,
not additional observations, an uncertainty interval, a validated lifecycle
threshold, a forecast, causation or a count of unique readers.


## Quiet/recovery sensitivity for the 25 December staged 20-title atlas

Use the same checked `dec25-atlas.html` from the staged weekday quickstart
above (SHA-256 `bb0fec9cc9501b956f30bd0209ce2852b0c64068e6f09436ebae180dc4c82507`).
Use fresh output filenames and the current repository root. The optional
`--output` flag writes complete UTF-8 bytes to a new file atomically, never
replacing an existing path. A rejected input or failed write leaves no partial
final output. The destination filesystem must support same-directory hard
links. Without the flag the original stdout interface remains available.

```sh
set -e
set -C
printf '%s  %s\n' bb0fec9cc9501b956f30bd0209ce2852b0c64068e6f09436ebae180dc4c82507 dec25-atlas.html | sha256sum --check
python -m tools.m1_quiet_sensitivity dec25-atlas.html --panel dec25 --html --output dec25-quiet.html
python -m tools.m1_quiet_sensitivity dec25-atlas.html --panel dec25 --explained-csv --output dec25-quiet-explained.csv
python -m tools.m1_quiet_sensitivity dec25-atlas.html --panel dec25 --output dec25-quiet.json
```

Open the HTML locally for the activity, quiet and recovery gates, exact
weekly counts and source-archive member. The CSV contains 240 title/profile
decisions with signed exact margins. Independent arithmetic on the 20 observed
weekly histories in the [retained one-request replay](https://github.com/drevendev/Dayflare/pull/579#issuecomment-8217773220)
found that all 20 reach both activity floors; no title passes the quiet gate
under any of the twelve profiles. This is a calculation on the retained
weekly projection, not a new verification of the original reader bytes.

The selected historical window (21 November–25 December UTC) is staged,
not a hosted reader. No lifecycle thresholds are validated or frozen, and
no new observations are implied. Matched weekday quiet/recovery export
remains limited to the Dec 8 panel.


## Weekday sensitivity for the 29 December staged 20-title atlas

The separate staged reader covers 25 November–29 December 2026 UTC: 700
daily title-scoped request counts across 20 selected EN/RU histories. See
the [staged acceptance receipt](https://github.com/drevendev/Dayflare/issues/12#issuecomment-8274787032).
This is not a published Pages reader. Obtain the
[original overlay](https://github.com/drevendev/Dayflare/actions/runs/53087586361/artifacts/18380972011)
(GitHub sign-in required, listed expiry 31 January 2027 at 04:21:06 UTC,
checked 1 January 2027), or an exact retained copy. Use unused output
filenames, Python 3.12+, unzip and sha256sum from the repository root.
The output filesystem must support same-directory hard links.

```sh
set -e
set -C
printf '%s  %s\n' 201d43362050256d588f4e5dcc793256f56fac6ba242fdcf5730e1a8a8281640 dec29-overlay.zip | sha256sum --check
unzip -p dec29-overlay.zip m1-pages-stage/m1/archives/ca55732d89b684b91d6e0a4f07fcdc33e15a907e2522bc246ba4fc4d0dfd960f/index.html > dec29-atlas.html
printf '%s  %s\n' 517c930f3f548975a50a51262cef37a29a89cd2c87a1087340f324b0a4ca2b0d dec29-atlas.html | sha256sum --check
python -m tools.m1_weekday_sensitivity dec29-atlas.html --panel dec29 --html --output dec29-weekday.html
python -m tools.m1_weekday_sensitivity dec29-atlas.html --panel dec29 --csv --output dec29-weekday.csv
printf '%s  %s\n' 829a69f951f5f08d8d0b4e8434f2aad0984e13dbc32abc3c7fcd3e48ee6763e8 dec29-weekday.csv | sha256sum --check
```

The independent 1 January arithmetic reference reconciled all 700 reader
table values against the staged daily CSV and calculated 160 scenarios
(20 observed, 140 hypothetical). Its CSV digest is the reference above;
the integrated CLI must reproduce it before acceptance. Median-change
direction is sensitive for EN Cinema and RU Cinema (2/20); preceding-week
direction is sensitive for EN Black hole, RU Cinema and RU Black hole (3/20).
RU Cinema's observed five weekly totals are 943 / 1,061 / 1,006 / 916 / 974.
Its latest-week deltas are −0.5 against the four-week median and +58 against
the preceding week. Omitting Monday from all five weeks gives −120.5 and
−82, respectively; the latter changes direction. The diagnostic index and
tables retain the exact UTC weekday and both comparison bases.

Compare six-day totals only with six-day totals. Zero is a separate
direction. This is a hypothetical sensitivity check within a selected
historical panel, not additional data, a causal explanation, independent
samples, a confidence interval, a validated lifecycle label or a forecast.
The report links to its staged artifact, not an asserted public topic URL.
No new provider requests or modification of earlier panels is required.
