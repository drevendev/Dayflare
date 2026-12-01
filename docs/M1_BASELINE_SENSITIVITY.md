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
