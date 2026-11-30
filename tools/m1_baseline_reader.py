"""Render the pinned D02 diagnostic as a separate, no-JavaScript offline reader."""
import argparse
import sys
from decimal import Decimal
from fractions import Fraction
from html import escape

from .m1_baseline_sensitivity import PANELS, report

ROUTES = {
    "10": "dayflare-10-2026-11-24.html",
    "19": "dayflare-19-2026-11-23-v2.html",
}
PAGES = "https://drevendev.github.io/Dayflare/"
CSS = """
* { box-sizing: border-box; }
body { margin: 0; background: #f4f7fa; color: #17283b; font: 1rem/1.55 system-ui, sans-serif; }
main { max-width: 72rem; margin: auto; padding: clamp(1rem, 4vw, 3rem); }
h1 { font-size: clamp(1.7rem, 4vw, 2.7rem); line-height: 1.15; margin: .25rem 0 .8rem; }
h2 { font-size: 1.3rem; margin-top: 2rem; }
.kicker { color: #38536e; font-weight: 650; }
.summary { background: #e6eef6; border-radius: .75rem; padding: 1rem; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 17rem), 1fr)); gap: .85rem; list-style: none; padding: 0; }
.card { min-width: 0; border: 1px solid #bbcbd9; border-radius: .75rem; padding: 1rem; background: white; overflow-wrap: anywhere; }
.card.sensitive { border: 2px solid #98520e; }
h3 { margin: .2rem 0; font-size: 1.12rem; }
.status { font-weight: 650; color: #38536e; }
.sensitive .status { color: #844406; }
dl { margin: .8rem 0; }
dt { color: #38536e; font-size: .9rem; }
dd { margin: 0 0 .65rem; font-weight: 650; font-variant-numeric: tabular-nums; }
a { color: #164c85; display: inline-block; padding: .35rem 0; }
a:focus-visible { outline: 3px solid #164c85; outline-offset: 3px; }
code { overflow-wrap: anywhere; }
"""


def number(value):
    exact = Fraction(value)
    if exact.denominator not in (1, 2, 4):
        raise ValueError("unexpected diagnostic denominator")
    return format(Decimal(exact.numerator) / Decimal(exact.denominator), "+,f") if exact else "0"


def render(panel, data):
    """Render an already validated diagnostic; no network or source mutation."""
    route = ROUTES[panel]
    rows = data["rows"]
    cards = []
    for row in sorted(rows, key=lambda item: not item["direction_sensitive"]):
        project, page_id = row["project_page_id"].split(":")
        if project not in ("en.wikipedia", "ru.wikipedia") or not page_id.isascii() or not page_id.isdecimal():
            raise ValueError("unexpected local identity")
        edition = project[:2]
        href = PAGES + route + "#detail-" + project.replace(".", "-") + "-" + page_id
        sensitive = row["direction_sensitive"]
        status = "Direction changes when a prior week is omitted" if sensitive else "Direction unchanged in this omit-one test"
        cards.append(
            '<li class="card' + (' sensitive' if sensitive else '') + '">'
            '<p class="kicker">' + edition.upper() + ' · Page ID ' + page_id + '</p>'
            '<h3 lang="' + edition + '">' + escape(row["title"]) + '</h3>'
            '<p class="status">' + status + '</p><dl>'
            '<dt>Possible delta (requests)</dt><dd>' + number(row["leave_one_out_min_delta"]) + ' to '
            + number(row["leave_one_out_max_delta"]) + '</dd>'
            '<dt>Mean-based delta (requests)</dt><dd>' + number(row["mean_delta_exact"]) + '</dd>'
            '<dt>Mean vs median direction</dt><dd>' + ('Different' if row["mean_direction_differs"] else 'Same')
            + '</dd></dl><a href="' + href + '">Inspect exact title history</a></li>'
        )
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>Dayflare · Baseline sensitivity</title><style>' + CSS + '</style></head><body><main>'
            '<p class="kicker">Dayflare / Offline diagnostic</p><h1>Would a different baseline change the direction?</h1>'
            '<p>Latest complete seven-day request count minus the median of the preceding four weeks. '
            'Omit one of those prior weeks at a time to see the possible deltas. Zero is its own direction.</p>'
            '<section class="summary" aria-labelledby="summary-title"><h2 id="summary-title">Selected dated panel</h2><p>'
            + escape(data["observation_start"]) + ' to ' + escape(data["observation_end"]) + ' UTC · '
            + str(data["coverage"]) + ' title histories</p><p><strong>' + str(data["direction_sensitive_count"])
            + ' / ' + str(data["coverage"]) + ' direction-sensitive</strong> · '
            + str(data["mean_direction_differs_count"]) + ' differ under the mean alternative.</p></section>'
            '<h2>Exact diagnostic by title</h2><p>Direction-sensitive titles are shown first. '
            'An unchanged direction in this test does not establish a stable trend.</p><ul class="grid">'
            + ''.join(cards) + '</ul><h2>Method and limits</h2>'
            '<p>Selected title-scoped Wikimedia pageview requests, not unique people or a representative ranking. '
            'This is not a confidence interval, significance test, forecast, or lifecycle classification. '
            'Source transport is runtime-reported, not independently authenticated. No new data were collected. '
            'Title-history links open the separate dated atlas online.</p><p>Diagnostic: <code>'
            + escape(data["diagnostic_version"]) + '</code><br>Input: <code>' + escape(data["source_csv"])
            + '</code><br>SHA-256: <code>' + escape(data["source_csv_sha256"]) + '</code></p></main></body></html>\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", choices=tuple(PANELS))
    args = parser.parse_args()
    try:
        sys.stdout.buffer.write(render(args.panel, report(args.panel)).encode("utf-8"))
    except (ValueError, OSError) as exc:
        parser.exit(2, f"BASELINE_READER_REJECTED: {exc}")


if __name__ == "__main__":
    main()
