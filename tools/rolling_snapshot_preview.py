"""Build a deterministic, accessible LOCAL HTML atlas from one retained source bundle.

No source authentication, page-ID history, release promotion, Pages deployment or
live refresh is implied. The export cannot overwrite an earlier local preview.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import tempfile
import sys
from urllib.parse import quote, urlencode


def _label(value: int | Fraction) -> str:
    value = Fraction(value)
    sign = "−" if value < 0 else ""
    n = abs(value.numerator)
    if value.denominator == 1:
        return sign + f"{n:,}"
    if value.denominator == 2:
        return sign + f"{n // 2:,}.5"
    raise ValueError("unexpected fractional pageview total")


def _signed(value: Fraction) -> str:
    return ("+" if value > 0 else "") + _label(value)


def _lift(delta: Fraction, baseline: Fraction) -> str:
    if baseline == 0:
        return "Unavailable (zero baseline)"
    with localcontext() as ctx:
        ctx.prec = 32
        result = (Decimal(delta.numerator) * Decimal(baseline.denominator) * 100 /
                  (Decimal(delta.denominator) * Decimal(baseline.numerator)))
    return "≈" + ("+" if result > 0 else "") + f"{result:.1f}%"


def _weekly(row: dict):
    daily = row["daily"]
    totals = [sum(point["views"] for point in daily[i:i + 7]) for i in range(0, 35, 7)]
    ordered = sorted(totals[:4])
    baseline = Fraction(ordered[1] + ordered[2], 2)
    return totals, baseline, Fraction(totals[-1]) - baseline


def _latest_week_step(weeks: list[int]) -> int:
    """Last complete UTC week minus the immediately preceding complete week.

    This short-term step is distinct from the four-week median comparison.
    """
    if len(weeks) != 5 or any(type(value) is not int or value < 0 for value in weeks):
        raise ValueError("latest-week step needs five nonnegative integer totals")
    return weeks[-1] - weeks[-2]



def _weekly_bars(weeks: list[int], observation_end: str) -> str:
    """Zero-origin five-week chart with visible UTC dates and exact accessible values."""
    if len(weeks) != 5 or any(type(value) is not int or value < 0 for value in weeks):
        raise ValueError("weekly chart needs five nonnegative integer totals")
    try:
        if type(observation_end) is not str:
            raise ValueError("non-string UTC date")
        end = date.fromisoformat(observation_end)
        if end.isoformat() != observation_end:
            raise ValueError("noncanonical UTC date")
        first = end - timedelta(days=34)
    except (ValueError, OverflowError) as exc:
        raise ValueError("weekly chart needs canonical complete UTC observation end") from exc
    # Fixed English month names avoid locale-dependent published HTML/checksums.
    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul",
              "Aug", "Sep", "Oct", "Nov", "Dec")
    peak = max(weeks)
    bars, values = [], []
    for index, count in enumerate(weeks):
        week_start = first + timedelta(days=index * 7)
        week_end = week_start + timedelta(days=6)
        height = 0 if peak == 0 else (count * 100 + peak // 2) // peak
        bars.append(
            '<span class="week-bar"><span class="bar-track"><span class="bar-fill" '
            'style="height:' + str(height) + '%"></span></span><time class="bar-index" datetime="'
            + week_start.isoformat() + '">' + f"{week_start.day:02d} "
            + months[week_start.month - 1] + '</time></span>'
        )
        values.append(f"week {index + 1} {week_start.isoformat()} to "
                      f"{week_end.isoformat()} UTC: {_label(count)} requests")
    return ('<div class="week-bars" role="img" aria-label="'
            + escape("Weekly requests, oldest to newest: " + "; ".join(values), quote=True)
            + '">' + "".join(bars) + '</div>')


def _detail_weekly_totals(weeks: list[int], observation_end: str) -> str:
    """Five exact dated weekly totals alongside one title's detailed evidence.

    Uses the same already-validated daily-derived totals as the overview and
    comparison. Native disclosure works without JavaScript or a chart legend.
    """
    if len(weeks) != 5 or any(type(total) is not int or total < 0 for total in weeks):
        raise ValueError("detail needs five nonnegative integer weekly totals")
    try:
        if type(observation_end) is not str:
            raise ValueError("non-string observation end")
        end = date.fromisoformat(observation_end)
        if end.isoformat() != observation_end:
            raise ValueError("noncanonical observation end")
        first = end - timedelta(days=34)
    except (ValueError, OverflowError) as exc:
        raise ValueError("detail needs canonical complete UTC observation end") from exc
    items = []
    for index, total in enumerate(weeks):
        # No predecessor exists within this bounded observation for week one.
        step = (' · Δ vs previous UTC week: ' +
                _signed(Fraction(total - weeks[index - 1])) + ' requests'
                if index else
                ' · Δ unavailable (no preceding week in this snapshot)')
        start = first + timedelta(days=index * 7)
        finish = start + timedelta(days=6)
        items.append(
            '<li><time datetime="' + start.isoformat() + '">' + start.isoformat() +
            '</time> – <time datetime="' + finish.isoformat() + '">' +
            finish.isoformat() + '</time> UTC: <strong>' + _label(total) +
            ' requests</strong><span class="week-step">' + step + '</span></li>'
        )
    return (
        '<details class="detail-weeks"><summary>Five exact weekly totals (UTC)</summary>'
        '<ol>' + "".join(items) + '</ol>'
        '<p class="muted">The last complete week is compared with the median of '
        'the preceding four weekly totals, not their sum. These are selected '
        'title-scoped requests, not unique people. Week-over-week Δ compares '
        'consecutive complete UTC weeks, not the four-week median; the first '
        'week has no preceding observed week (unavailable, not zero).</p></details>'
    )


def _daily_rise(daily: list[dict]) -> tuple[int, str | None]:
    """Largest positive change across 34 adjacent complete UTC days.

    Zero means no observed positive step, not missing history. The first of 35
    days has no predecessor; tied positive steps choose their earliest date.
    """
    if (type(daily) is not list or len(daily) != 35 or any(
            type(point) is not dict or type(point.get("views")) is not int or
            not 0 <= point["views"] < 2**53 or
            type(point.get("date")) is not str for point in daily)):
        raise ValueError("daily rise needs 35 exact nonnegative dated observations")
    try:
        first = date.fromisoformat(daily[0]["date"])
        for index, point in enumerate(daily):
            observed = date.fromisoformat(point["date"])
            if (observed.isoformat() != point["date"] or
                    (observed - first).days != index):
                raise ValueError("missing, repeated, unordered or noncanonical UTC day")
    except (ValueError, OverflowError) as exc:
        raise ValueError("daily rise needs 35 consecutive canonical UTC days") from exc
    largest, observed_date = 0, None
    for previous, current in zip(daily, daily[1:]):
        change = current["views"] - previous["views"]
        if change > largest:
            largest, observed_date = change, current["date"]
    return largest, observed_date


def _daily_curve(daily: list[dict], evidence_id: str | None = None) -> str:
    """Zero-origin, no-JavaScript 35-day history plot; exact values remain tabular."""
    if (len(daily) != 35 or any(type(point) is not dict or
        type(point.get("views")) is not int or point["views"] < 0 or
        type(point.get("date")) is not str for point in daily)):
        raise ValueError("daily chart needs 35 dated nonnegative integer observations")
    # The x coordinates assume adjacent UTC days. Never compress a missing day
    # or plot duplicates/out-of-order observations as an uninterrupted history.
    try:
        first_day = date.fromisoformat(daily[0]["date"])
        for index, point in enumerate(daily):
            observed_day = date.fromisoformat(point["date"])
            if (point["date"] != observed_day.isoformat() or
                    (observed_day - first_day).days != index):
                raise ValueError("nonconsecutive or noncanonical day")
    except ValueError as exc:
        raise ValueError("daily chart needs 35 consecutive canonical UTC dates") from exc
    # Link to evidence only for a validated, edition+page-ID-scoped detail.
    if evidence_id is not None and (
            type(evidence_id) is not str or not evidence_id.startswith("detail-") or
            any(char not in "abcdefghijklmnopqrstuvwxyz0123456789-"
                for char in evidence_id)):
        raise ValueError("invalid detail identity for daily peak link")
    peak = max(point["views"] for point in daily)
    points = " ".join(
        f'{12 + index * 10},{90 - ((point["views"] * 74 + peak // 2) // peak if peak else 0)}'
        for index, point in enumerate(daily)
    )
    first, last = daily[0]["date"], daily[-1]["date"]
    peak_dates = [point["date"] for point in daily if point["views"] == peak]
    if peak == 0:
        # All-zero days have no meaningful event or unique high-water day.
        peak_context = "no distinct peak: all 35 UTC days recorded zero requests"
        peak_caption = " · no distinct peak (0 requests on all 35 days)"
    else:
        first_peak = peak_dates[0]  # daily was checked as consecutive UTC dates
        other_days = len(peak_dates) - 1
        peak_context = "first peak on " + first_peak + " UTC"
        peak_caption = (' · first peak <time datetime="' + first_peak + '">' +
                        first_peak + '</time> UTC')
        if evidence_id is not None:
            peak_caption += (' · <a class="daily-peak-jump" href="#' +
                             'day-' + evidence_id + '-' + first_peak +
                             '">Jump to exact daily row ↓</a>')
        if other_days:
            tied = str(other_days) + (" other UTC day" if other_days == 1 else " other UTC days")
            peak_context += "; also on " + tied
            peak_caption += " (also on " + tied + ")"
    label = ("Daily requests, " + first + " to " + last + " UTC; peak " +
             f"{peak:,}" + " requests; zero-origin chart. " + peak_context +
             ". Exact values in the table below.")
    return ('<figure class="daily-curve"><svg viewBox="0 0 364 104" role="img" '
            'aria-label="' + escape(label, quote=True) + '">'
            '<line class="daily-zero" x1="12" y1="90" x2="352" y2="90"/>'
            '<polyline class="daily-line" points="' + points + '"/>'
            '</svg><figcaption>35 daily requests · ' + escape(first) + ' → ' + escape(last) +
            ' UTC · peak ' + f"{peak:,}" + peak_caption +
            '. Zero-origin; exact values below.</figcaption></figure>')


def _uid(row: dict) -> str:
    return "detail-" + row["project"].replace(".", "-") + "-" + str(row["page_id"])


def _article_href(project: str, title: str) -> str:
    """Link an observed title to its edition, without claiming ID continuity."""
    hosts = {"en.wikipedia": "en.wikipedia.org", "ru.wikipedia": "ru.wikipedia.org"}
    try:
        host = hosts[project]
    except KeyError as exc:
        raise ValueError("unsupported Wikipedia edition for title link") from exc
    return "https://" + host + "/wiki/" + quote(title.replace(" ", "_"), safe="")


def _page_id_href(project: str, page_id: int) -> str:
    """Link the selected numeric ID to the CURRENT page, not a 35-day ID history."""
    hosts = {"en.wikipedia": "en.wikipedia.org", "ru.wikipedia": "ru.wikipedia.org"}
    if project not in hosts:
        raise ValueError("unsupported Wikipedia edition for page-ID link")
    if type(page_id) is not int or not 0 < page_id <= 9007199254740991:
        raise ValueError("page ID must be a positive safe integer")
    return "https://" + hosts[project] + "/wiki/Special:Redirect/page/" + str(page_id)


def _spotlights(rows: list[dict], observation_end: str) -> tuple[str, str]:
    """No-JS exact sample highlights: largest signed absolute weekly changes.

    Stable editorial order breaks ties. Never infer a lifecycle label, cause,
    representative rank, page-ID continuity or cross-edition equivalence.
    """
    # The observation end is already validated by the source gate. Keep the
    # labelled week fixed to that source window rather than the viewer clock.
    week_start = (date.fromisoformat(observation_end) - timedelta(days=6)).isoformat()

    def one(positive: bool) -> str:
        evidence = []
        for index, row in enumerate(rows):
            delta = _weekly(row)[2]
            if (delta > 0) if positive else (delta < 0):
                evidence.append((abs(delta), -index, row, delta))
        label = "Largest increase" if positive else "Largest decrease"
        if not evidence:
            return ('<div class="spotlight spotlight-empty"><span class="badge">'
                    + label + '</span><p>No ' + ("positive" if positive else "negative")
                    + ' weekly change among these selected title histories.</p></div>')
        _, _, row, delta = max(evidence, key=lambda entry: (entry[0], entry[1]))
        edition = "EN" if row["project"] == "en.wikipedia" else "RU"
        weeks, baseline, _ = _weekly(row)
        return ('<a class="spotlight" href="#' + _uid(row) + '"><span class="badge">'
                + label + ' · ' + edition + '</span><strong' + (' lang="ru"' if edition == "RU" else '') + '>'
                + escape(row["title"]) + '</strong><span class="spotlight-number">'
                + escape(_signed(delta)) + ' requests vs four-week median</span>'
                + '<span class="spotlight-context">Last complete UTC week '
                + escape(week_start) + '–' + escape(observation_end) + ': '
                + _label(weeks[-1]) + ' requests; preceding four-week median '
                + _label(baseline) + ' requests.</span>'
                + '<span>Inspect 35 exact UTC days ↗</span></a>')
    return one(True), one(False)



def _subject_examples(rows: list[dict], subjects: dict[tuple[str, int], str]) -> str:
    """Source-derived jump links into one measured example per present subject.

    Choose the largest absolute signed seven-day change within the selected
    subject only, breaking ties by original selection order. This is not a
    Wikipedia-wide ranking, a category filter or a lifecycle classifier.
    """
    selected: dict[str, tuple[dict, Fraction]] = {}
    counts: dict[str, int] = {}
    for row in rows:
        subject = subjects[(row["project"], row["page_id"])]
        counts[subject] = counts.get(subject, 0) + 1
        delta = _weekly(row)[2]
        if subject not in selected or abs(delta) > abs(selected[subject][1]):
            selected[subject] = (row, delta)
    links = []
    for subject in sorted(selected):
        row, delta = selected[subject]
        edition = "EN" if row["project"] == "en.wikipedia" else "RU"
        links.append(
            '<a class="subject-example" href="#' + _uid(row) + '">'
            '<span class="badge">' + escape(subject.title()) + ' · '
            + str(counts[subject]) + ' selected</span>'
            '<strong' + (' lang="ru"' if edition == "RU" else '') + '>' + escape(row["title"]) + '</strong>'
            '<span>' + edition + ' · ' + escape(_signed(delta))
            + ' requests vs four-week median</span></a>'
        )
    return "".join(links)



def _subject_change_coverage(rows: list[dict], subjects: dict[tuple[str, int], str],
                             observation_end: str) -> str:
    """Exact two-window/edition coverage for the selected 35-day title cohort.

    The four-week-median delta and final-vs-prior complete UTC week step are
    distinct signed measures, derived from the same exact five weekly totals.
    The static table works without JavaScript; neither measure is a trend label.
    """
    if not rows:
        return '<p id="subject-change-empty">No selected subject histories available.</p>'
    counts: dict[str, dict] = {}
    for row in rows:
        identity = (row["project"], row["page_id"])
        if identity not in subjects:
            raise ValueError("subject coverage missing selected identity")
        edition = row["project"]
        if edition not in ("en.wikipedia", "ru.wikipedia"):
            raise ValueError("unsupported edition in subject coverage")
        subject = subjects[identity]
        weeks, _, delta = _weekly(row)
        entry = counts.setdefault(subject, {"en": 0, "ru": 0, "positive": 0,
                                            "negative": 0, "zero": 0, "step_gain": 0,
                                            "step_drop": 0, "step_zero": 0, "example": None})
        entry["en" if edition == "en.wikipedia" else "ru"] += 1
        entry["positive" if delta > 0 else "negative" if delta < 0 else "zero"] += 1
        step = _latest_week_step(weeks)
        entry["step_gain" if step > 0 else "step_drop" if step < 0 else "step_zero"] += 1
        example = entry["example"]
        if example is None or abs(delta) > abs(example[1]):
            entry["example"] = (row, delta)
    summary = [
        '<div class="subject-signal-overview" aria-labelledby="subject-signal-heading">',
        '<h4 id="subject-signal-heading">Direction mix in selected subjects</h4>',
        '<p class="muted">Each bar represents 100% of its own selected subject, '
        'not Wikipedia-wide traffic or a comparison of subject popularity. '
        'The bar and first line compare the final complete UTC week with the '
        'median of the preceding four complete UTC weeks. Segments run '
        'left to right: increase, decrease, no change. Exact counts are '
        'written beside every bar.</p>',
        '<p class="muted">The second line of each subject compares the final complete '
        'UTC week with the immediately preceding complete UTC week (ending '
        + escape(observation_end) + ' UTC). These are two distinct signed '
        'comparisons, not validated trends or a ranking of subjects.</p>',
        '<ul class="subject-signal-list">'
    ]
    for subject in sorted(counts):
        entry = counts[subject]
        selected = entry["en"] + entry["ru"]
        if selected != entry["positive"] + entry["negative"] + entry["zero"]:
            raise ValueError("subject sign and edition coverage mismatch")
        if selected != entry["step_gain"] + entry["step_drop"] + entry["step_zero"]:
            raise ValueError("subject week-step coverage mismatch")
        segments = []
        for direction, css_class in (("positive", "up"), ("negative", "down"),
                                     ("zero", "even")):
            amount = entry[direction]
            if amount:
                segments.append('<span class="signal-segment signal-' + css_class +
                                '" style="flex:' + str(amount) + '"></span>')
        summary.append(
            '<li class="signal-item"><strong class="signal-label">' +
            escape(subject.replace("/", " / ").title()) + '</strong>'
            '<span class="signal-counts">Vs four-week median: Increase ' + str(entry["positive"]) +
            ' · Decrease ' + str(entry["negative"]) +
            ' · No change ' + str(entry["zero"]) +
            ' / ' + str(selected) + ' selected</span>'
            '<span class="signal-step-counts">Latest full UTC week vs prior: Gain ' +
            str(entry["step_gain"]) + ' · Drop ' + str(entry["step_drop"]) +
            ' · No change ' + str(entry["step_zero"]) +
            ' / ' + str(selected) + ' selected</span>'
            '<div class="signal-track" aria-hidden="true">' +
            ''.join(segments) + '</div></li>'
        )
    summary.append('</ul></div>')
    lines = summary + [
        '<p class="subject-scroll-note" id="subject-coverage-scroll-tip">'
        'On narrow screens, swipe sideways to see EN, RU and changes. '
        'Columns separate four-week-median change from prior-week movement. '
        'Keyboard: focus the table, then use the left and right arrow keys. '
        'Subject names remain visible.</p>',
        '<div class="scroll subject-coverage-scroll" tabindex="0" '
        'aria-describedby="subject-coverage-scroll-tip" '
        'aria-label="Scrollable selected-subject change coverage table">',
        '<table id="subject-change-coverage"><caption>Selected title histories by subject; '
        'four-week-median change and separate final-vs-prior complete UTC week movement, ending '
        + escape(observation_end) + ' UTC. Not Wikipedia-wide.</caption>',
        '<thead><tr><th scope="col">Subject / inspect example</th>'
        '<th scope="col">Selected</th><th scope="col">EN</th><th scope="col">RU</th>'
        '<th scope="col">Median increase</th><th scope="col">Median decrease</th>'
        '<th scope="col">Median no change</th>'
        '<th scope="col">Week gain</th><th scope="col">Week drop</th>'
        '<th scope="col">Week no change</th></tr></thead><tbody>'
    ]
    for subject in sorted(counts):
        entry = counts[subject]
        selected = entry["en"] + entry["ru"]
        if selected != entry["positive"] + entry["negative"] + entry["zero"]:
            raise ValueError("subject sign and edition coverage mismatch")
        if selected != entry["step_gain"] + entry["step_drop"] + entry["step_zero"]:
            raise ValueError("subject week-step coverage mismatch")
        example_row, _ = entry["example"]
        lines.append(
            '<tr><th scope="row"><a href="#' + _uid(example_row) + '" data-filter-subject="' +
            escape(subject, quote=True) + '">'
            + escape(subject.replace("/", " / ").title()) + '</a></th>'
            + ''.join('<td>' + str(value) + '</td>' for value in (
                selected, entry["en"], entry["ru"], entry["positive"],
                entry["negative"], entry["zero"], entry["step_gain"],
                entry["step_drop"], entry["step_zero"]))
            + '</tr>'
        )
    return ''.join(lines) + '</tbody></table></div>'


_FILTER_SCRIPT = r"""(function () {
    "use strict";
    const form = document.getElementById("atlas-filters");
    const results = document.getElementById("atlas-results");
    const empty = document.getElementById("atlas-empty");
    const cards = Array.from(document.querySelectorAll(".cards > .card"));
    const comparisonRows = Array.from(document.querySelectorAll("#compare-table tbody tr"));
    const compareResults = document.getElementById("compare-results");
    const compareEmpty = document.getElementById("compare-empty");
    const query = document.getElementById("atlas-query");
    const edition = document.getElementById("atlas-edition");
    const subject = document.getElementById("atlas-subject");
    const order = document.getElementById("atlas-order");
    const change = document.getElementById("atlas-change");
    const stepDirection = document.getElementById("atlas-step-direction");
    const link = document.getElementById("atlas-filter-link");
    const warning = document.getElementById("atlas-filter-warning");
    const snapshot = document.getElementById("share-restore");
    const csvButton = document.getElementById("compare-csv");
    const csvStatus = document.getElementById("compare-csv-status");
    const subjectCsvButton = document.getElementById("subject-coverage-csv");
    const subjectCsvStatus = document.getElementById("subject-coverage-csv-status");
    const visibleDailyButton = document.getElementById("compare-daily-csv");
    const visibleDailyStatus = document.getElementById("compare-daily-csv-status");
    const visibleChangesButton = document.getElementById("compare-week-changes-csv");
    const visibleChangesStatus = document.getElementById("compare-week-changes-csv-status");
    const pairForm = document.getElementById("pair-form");
    const pairLeft = document.getElementById("pair-left");
    const pairRight = document.getElementById("pair-right");
    const pairOutput = document.getElementById("pair-output");
    const pairChanges = document.getElementById("pair-changes");
    const pairChangesBody = document.querySelector("#pair-changes-table tbody");
    const pairCharts = document.getElementById("pair-daily-charts");
    const pairRows = document.querySelector("#pair-table tbody");
    const pairStatus = document.getElementById("pair-status");
    const pairShare = document.getElementById("pair-share");
    const pairCsvButton = document.getElementById("pair-csv");
    const pairChangeCsvButton = document.getElementById("pair-change-csv");
    const pairChangeCsvStatus = document.getElementById("pair-change-csv-status");
    const pairCsvStatus = document.getElementById("pair-csv-status");
    const pairDailyCsvButton = document.getElementById("pair-daily-csv");
    const pairDailyCsvStatus = document.getElementById("pair-daily-csv-status");
    const cardsContainer = document.querySelector(".cards");
    const compareBody = document.querySelector("#compare-table tbody");
    if (!form || !results || !empty || !cards.length || !query || !edition ||
        !subject || !order || !change || !stepDirection || !cardsContainer || !compareBody || !link || !warning || !snapshot || !compareResults ||
        !compareEmpty || !csvButton || !csvStatus || !visibleDailyButton || !visibleDailyStatus ||
         !visibleChangesButton || !visibleChangesStatus ||
        !pairForm || !pairLeft || !pairRight ||
        !pairOutput || !pairChanges || !pairChangesBody || !pairRows || !pairCharts || !pairStatus || !pairShare || !pairCsvButton || !pairCsvStatus ||
        !pairChangeCsvButton || !pairChangeCsvStatus ||
        !pairDailyCsvButton || !pairDailyCsvStatus ||
        comparisonRows.length !== cards.length ||
        !/^[0-9a-f]{64}$/.test(snapshot.dataset.dataset || "")) return;
    const bySeries = new Map(cards.map(card => [card.dataset.series, card]));
    const weekHeaders = Array.from(document.querySelectorAll(
        "#compare-table thead th[data-week-start]"));
    if (bySeries.size !== cards.length ||
        new Set(comparisonRows.map(row => row.dataset.series)).size !== cards.length ||
        comparisonRows.some(row => !bySeries.has(row.dataset.series)) ||
        typeof BigInt !== "function" ||
        cards.some(card => !/^-?\d+$/.test(card.dataset.delta2 || "") ||
            !/^-?\d+$/.test(card.dataset.weekStep || "") ||
            !/^\d+$/.test(card.dataset.baseline2 || "") ||
             !/^\d+$/.test(card.dataset.lastWeek || "") ||
              !/^\d+$/.test(card.dataset.dailyRise || "")) ||
        weekHeaders.length !== 5 || weekHeaders.some(th =>
            !/^\d{4}-\d{2}-\d{2}$/.test(th.dataset.weekStart || "") ||
            !/^\d{4}-\d{2}-\d{2}$/.test(th.dataset.weekEnd || ""))) return;
    // Share from the mutable Pages entrypoint points to its already-staged
    // byte-identical immutable archive. Inside archives or offline previews,
    // existing relative query links must remain within their own HTML.
    // An offline downloaded HTML can also be named m1/index.html, without
    // an archives/ sibling. Preserve same-file shares under the file: scheme.
    const mutableM1 = (window.location.protocol === "http:" ||
                       window.location.protocol === "https:") &&
        /\/m1\/(?:index\.html)?$/.test(window.location.pathname);
    const shareBase = mutableM1
        ? new URL("archives/" + snapshot.dataset.dataset + "/index.html", window.location.href)
        : new URL(window.location.href);
    if (mutableM1) {
        for (const anchor of document.querySelectorAll(".share-action a, .detail-share a")) {
            const relative = new URL(anchor.getAttribute("href"), window.location.href);
            relative.pathname = shareBase.pathname;
            anchor.href = relative.toString();
        }
    }
    const keys = ["af_dataset", "af_query", "af_edition", "af_subject"];
    const sortModes = new Set(["editorial", "volume", "daily-rise", "increase", "decrease",
                               "step-rise", "step-fall", "relative-increase", "relative-decrease"]);
    const changeModes = new Set(["all", "positive", "negative", "unchanged"]);
    const stepModes = new Set([...changeModes, "opposite"]);
    const originalPosition = new Map(cards.map((card, index) => [card.dataset.series, index]));
    const rowBySeries = new Map(comparisonRows.map(row => [row.dataset.series, row]));
    // Fold Wikipedia URL underscores and whitespace for search only; never alter source titles or URLs.
    const normalized = value => value.normalize("NFC").toLowerCase()
        .replace(/ё/g, "е").replace(/_/g, " ").replace(/\s+/g, " ").trim();
    const csvSupported = typeof Blob === "function" && typeof URL.createObjectURL === "function";
    const params = new URLSearchParams(window.location.search);
    const requested = Array.from(params.keys()).some(key => key.startsWith("af_"));
    let invalid = false;
    if (requested) {
        const q = params.get("af_query");
        const ed = params.get("af_edition");
        const sub = params.get("af_subject");
        const sort = params.get("af_sort");
        const signed = params.get("af_change");
        const stepMode = params.get("af_step");
        const leftId = params.get("af_left");
        const rightId = params.get("af_right");
        const hasPair = leftId !== null || rightId !== null;
        invalid = Array.from(params.keys()).some(key =>
                !keys.includes(key) && !["af_sort", "af_change", "af_step", "af_left", "af_right"].includes(key)) ||
            keys.some(key => params.getAll(key).length !== 1) ||
            params.getAll("af_sort").length > 1 ||
            params.getAll("af_change").length > 1 ||
            params.getAll("af_step").length > 1 ||
            params.getAll("af_left").length > 1 ||
            params.getAll("af_right").length > 1 ||
            (hasPair && (!leftId || !rightId || leftId === rightId ||
                         !bySeries.has(leftId) || !bySeries.has(rightId))) ||
            (sort !== null && !sortModes.has(sort)) ||
            (signed !== null && !changeModes.has(signed)) ||
            (stepMode !== null && !stepModes.has(stepMode)) ||
            params.get("af_dataset") !== snapshot.dataset.dataset ||
            q === null || q.length > 120 || q !== q.trim() ||
            q !== q.normalize("NFC") || /[\u0000-\u001f\u007f]/.test(q) ||
            !Array.from(edition.options).some(option => option.value === ed) ||
            !Array.from(subject.options).some(option => option.value === sub);
        if (!invalid) {
            query.value = q;
            edition.value = ed;
            subject.value = sub;
            order.value = sort === null ? "editorial" : sort;
            change.value = signed === null ? "all" : signed;
            stepDirection.value = stepMode === null ? "all" : stepMode;
            if (hasPair) {
                pairLeft.value = leftId;
                pairRight.value = rightId;
            }
        }
    }
    function measuredOrder(a, b) {
        const fallback = originalPosition.get(a.dataset.series) -
            originalPosition.get(b.dataset.series);
        if (order.value === "editorial") return fallback;
        if (order.value === "volume") {
            // Exact last complete week, separate from absolute/relative change.
            const leftVolume = BigInt(a.dataset.lastWeek);
            const rightVolume = BigInt(b.dataset.lastWeek);
            if (leftVolume === rightVolume) return fallback;
            return leftVolume > rightVolume ? -1 : 1;
        }
        if (order.value === "daily-rise") {
            // Exact largest positive adjacent-day change, first day excluded.
            const leftRise = BigInt(a.dataset.dailyRise);
            const rightRise = BigInt(b.dataset.dailyRise);
            if (leftRise === rightRise) return fallback;
            return leftRise > rightRise ? -1 : 1;
        }
        if (order.value === "step-rise" || order.value === "step-fall") {
            // Last complete week minus its immediately prior complete week:
            // signed exact request counts, not the four-week median delta.
            const leftStep = BigInt(a.dataset.weekStep);
            const rightStep = BigInt(b.dataset.weekStep);
            if (leftStep === rightStep) return fallback;
            return ((leftStep > rightStep) === (order.value === "step-rise")) ? -1 : 1;
        }
        // The median of four integer weeks is integral or half-integral.
        // Compare doubled exact deltas without lossy Number conversion.
        const left = BigInt(a.dataset.delta2);
        const right = BigInt(b.dataset.delta2);
        if (order.value.startsWith("relative-")) {
            // Compare signed delta / median as exact rationals; tiny medians
            // are allowed but disclosed, while zero is never a percentage.
            const leftBase = BigInt(a.dataset.baseline2);
            const rightBase = BigInt(b.dataset.baseline2);
            if (leftBase === 0n || rightBase === 0n) {
                if (leftBase === rightBase) return fallback;
                return leftBase === 0n ? 1 : -1;
            }
            const difference = left * rightBase - right * leftBase;
            if (difference === 0n) return fallback;
            return ((difference > 0n) ===
                (order.value === "relative-increase")) ? -1 : 1;
        }
        if (left === right) return fallback;
        return ((left > right) === (order.value === "increase")) ? -1 : 1;
    }
    function update() {
        const text = normalized(query.value.trim());
        // Explicit current page-ID lookup; never infer ID continuity for title-scoped history.
        const queryIsPageId = text.startsWith("id:");
        const pageIdQuery = queryIsPageId ? text.slice(3) : "";
        const canonicalPageId = /^[1-9][0-9]*$/.test(pageIdQuery);
        let shown = 0;
        let enShown = 0;
        let ruShown = 0;
        let increaseShown = 0;
        let decreaseShown = 0;
        let unchangedShown = 0;
        let gainShown = 0;
        let dropShown = 0;
        let flatStepShown = 0;
        let oppositeShown = 0;
        const visible = new Set();
        for (const card of cards) {
            // Exact, integer doubled-delta sign; neither floating-point rounding
            // nor a lifecycle/causal label is involved in this filter.
            const signedDelta = BigInt(card.dataset.delta2);
            const signMatches = change.value === "all" ||
                (change.value === "positive" && signedDelta > 0n) ||
                (change.value === "negative" && signedDelta < 0n) ||
                (change.value === "unchanged" && signedDelta === 0n);
            // Independent latest-vs-prior-week sign, never the four-week-median sign.
            const weekStep = BigInt(card.dataset.weekStep);
            const oppositeSigns = (weekStep > 0n && signedDelta < 0n) ||
                (weekStep < 0n && signedDelta > 0n);
            const stepMatches = stepDirection.value === "all" ||
                (stepDirection.value === "positive" && weekStep > 0n) ||
                (stepDirection.value === "negative" && weekStep < 0n) ||
                (stepDirection.value === "unchanged" && weekStep === 0n) ||
                (stepDirection.value === "opposite" && oppositeSigns);
            const found = queryIsPageId ?
                (canonicalPageId && card.dataset.pageId === pageIdQuery) :
                normalized(card.dataset.title || "").includes(text);
            const match = found &&
                (edition.value === "all" || edition.value === card.dataset.edition) &&
                (subject.value === "all" || subject.value === card.dataset.subject) &&
                signMatches && stepMatches;
            card.hidden = !match;
            if (match) {
                shown++;
                if (card.dataset.edition === "en.wikipedia") enShown++;
                if (card.dataset.edition === "ru.wikipedia") ruShown++;
                if (signedDelta > 0n) increaseShown++;
                else if (signedDelta < 0n) decreaseShown++;
                else unchangedShown++;
                if (weekStep > 0n) gainShown++;
                else if (weekStep < 0n) dropShown++;
                else flatStepShown++;
                if (oppositeSigns) oppositeShown++;
                visible.add(card.dataset.series);
            }
        }
        for (const row of comparisonRows) row.hidden = !visible.has(row.dataset.series);
        // Keep the cards, exact-value comparison and exported CSV in the same order.
        for (const card of cards.slice().sort(measuredOrder)) {
            cardsContainer.appendChild(card);
            compareBody.appendChild(rowBySeries.get(card.dataset.series));
        }
        compareResults.textContent = "Showing " + shown + " of " + comparisonRows.length +
            " selected title histories in this comparison.";
        compareEmpty.hidden = shown !== 0;
        results.textContent = "Showing " + shown + " of " + cards.length +
            " selected title histories (not all Wikipedia pages). Visible: EN " +
            enShown + ", RU " + ruShown + "; weekly increases " + increaseShown +
            ", decreases " + decreaseShown + ", unchanged " + unchangedShown +
            " vs each title's four-week median. Latest vs prior UTC week: gains " +
            gainShown + ", drops " + dropShown + ", unchanged " + flatStepShown +
            "; opposite nonzero signs " + oppositeShown + ".";
        empty.hidden = shown !== 0;
        const url = new URL(shareBase.href);
        url.search = "";
        url.hash = "overview";
        url.searchParams.set("af_dataset", snapshot.dataset.dataset);
        url.searchParams.set("af_query", query.value.trim().normalize("NFC").slice(0, 120));
        url.searchParams.set("af_edition", edition.value);
        url.searchParams.set("af_subject", subject.value);
        url.searchParams.set("af_sort", order.value);
        url.searchParams.set("af_change", change.value);
        url.searchParams.set("af_step", stepDirection.value);
        link.href = url.toString();
        csvButton.disabled = shown === 0;
        visibleDailyButton.disabled = shown === 0;
        visibleChangesButton.disabled = shown === 0;
    }
    function drawPairDailyCharts(ids) {
        // Same exact UTC x-axis and shared zero-origin y-axis for both titles.
        // Check all source dates and weekly totals before showing any curve.
        const selected = ids.map(id => {
            const row = rowBySeries.get(id);
            const card = bySeries.get(id);
            const title = row && row.querySelector("th a");
            const weekly = row && Array.from(row.querySelectorAll("td"));
            if (!card || !title || !weekly || weekly.length !== 6)
                throw new Error("incomplete selected pair evidence");
            checkedWeeklyCells(id, weekly, card.dataset.delta2);
            const daily = exactDailyRows(id).map(([day, count]) =>
                ({day, requests: BigInt(count)}));
            return {title: title.textContent, edition: card.dataset.edition, daily};
        });
        const firstDay = selected[0].daily[0].day;
        const lastDay = selected[0].daily[34].day;
        if (selected.some(item => item.daily.length !== 35 ||
            item.daily[0].day !== firstDay || item.daily[34].day !== lastDay))
            throw new Error("incomparable daily windows");
        const maximum = selected.reduce((peak, item) =>
            item.daily.reduce((max, point) =>
                point.requests > max ? point.requests : max, peak), 0n);
        const note = document.createElement("p");
        note.className = "muted";
        note.textContent = "Daily requests, " + firstDay + " to " + lastDay +
            " UTC. Both title plots use the SAME zero-origin scale (0 to " +
            maximum.toString() + " requests). Heights are directly comparable; " +
            "source tables below contain every exact value.";
        const grid = document.createElement("div");
        grid.className = "pair-chart-grid";
        const svgNS = "http://www.w3.org/2000/svg";
        for (const item of selected) {
            const figure = document.createElement("figure");
            figure.className = "pair-daily-chart";
            const caption = document.createElement("figcaption");
            caption.textContent = (item.edition === "ru.wikipedia" ? "RU" : "EN") +
                " · " + item.title;
            if (item.edition === "ru.wikipedia") caption.lang = "ru";
            const svg = document.createElementNS(svgNS, "svg");
            svg.setAttribute("viewBox", "0 0 360 124");
            svg.setAttribute("role", "img");
            svg.setAttribute("aria-label", item.title + ": 35 UTC daily request counts; " +
                "shared zero-to-" + maximum.toString() + " request scale, " +
                firstDay + " to " + lastDay + ". Exact values in the daily table.");
            const zero = document.createElementNS(svgNS, "line");
            for (const [key, value] of Object.entries({
                x1: "12", y1: "108", x2: "348", y2: "108"}))
                zero.setAttribute(key, value);
            zero.setAttribute("class", "pair-zero-axis");
            const line = document.createElementNS(svgNS, "polyline");
            // BigInt ratios avoid truncation/NaN for counts above 2^53;
            // conversion to Number happens only after scaling to 0..96.
            const coordinates = item.daily.map((point, index) => {
                const x = 12 + Math.round(index * 336 / 34);
                const y = 108 - (maximum === 0n ? 0 :
                    Number((point.requests * 96n + maximum / 2n) / maximum));
                return x + "," + y;
            });
            line.setAttribute("points", coordinates.join(" "));
            line.setAttribute("class", "pair-daily-line");
            svg.append(zero, line);
            const legend = document.createElement("p");
            legend.className = "muted";
            legend.textContent = "0–" + maximum.toString() +
                " requests; same scale for both titles. Exact dates and counts below.";
            figure.append(caption, svg, legend);
            grid.appendChild(figure);
        }
        pairCharts.replaceChildren(note, grid);
        pairCharts.hidden = false;
    }

    function pairEvidenceValid(ids) {
        // Do not offer a pair Share, comparison or export when its exact
        // day-level evidence disagrees with the weekly values in the DOM.
        // Existing per-title source tables remain available for inspection.
        try {
            for (const id of ids) {
                const row = rowBySeries.get(id);
                const card = bySeries.get(id);
                if (!row || !card) return false;
                checkedWeeklyCells(id, Array.from(row.querySelectorAll("td")),
                                   card.dataset.delta2);
            }
            return true;
        } catch (error) {
            return false;
        }
    }

    // Differences between consecutive complete UTC weeks of one title.
    // Input weeks are already reconciled against all 35 daily source rows.
    function signedWeeklyChanges(counts) {
        const totals = counts.map(value => BigInt(value));
        return totals.map((value, index) => {
            if (index === 0) return "—"; // unavailable, not zero
            const delta = value - totals[index - 1];
            if (delta === 0n) return "0";
            return (delta > 0n ? "+" : "−") +
                (delta < 0n ? -delta : delta).toLocaleString("en-US");
        });
    }

    function renderPair() {
        const leftId = pairLeft.value;
        const rightId = pairRight.value;
        const valid = leftId && rightId && leftId !== rightId &&
            rowBySeries.has(leftId) && rowBySeries.has(rightId);
        const evidenceValid = Boolean(valid) && pairEvidenceValid([leftId, rightId]);
        pairRows.replaceChildren();
        pairChangesBody.replaceChildren();
        pairChanges.hidden = true;
        pairCharts.replaceChildren();
        pairCharts.hidden = true;
        pairOutput.hidden = !evidenceValid;
        pairShare.hidden = !evidenceValid;
        pairCsvButton.hidden = !evidenceValid || !csvSupported;
        pairChangeCsvButton.hidden = !evidenceValid || !csvSupported;
        pairDailyCsvButton.hidden = !evidenceValid || !csvSupported;
        pairCsvStatus.textContent = "";
        pairChangeCsvStatus.textContent = "";
        pairDailyCsvStatus.textContent = "";
        if (!evidenceValid) {
            pairStatus.textContent = valid ?
                "Comparison unavailable: exact daily and weekly evidence did not reconcile. Inspect the individual source tables below; no pair Share or CSV is offered." :
                (leftId && leftId === rightId) ?
                "Choose two different titles to compare." :
                "Choose two titles to compare five exact, aligned UTC weeks.";
            return;
        }
        // Clone only previously validated, source-derived rows; never calculate
        // a cross-title difference or treat editorial pairs as one entity.
        for (const id of [leftId, rightId]) {
            const row = rowBySeries.get(id).cloneNode(true);
            // The native comparison target must remain unique in the DOM.
            row.removeAttribute("id");
            row.removeAttribute("tabindex");
            row.hidden = false; // Discovery filters must not hide a chosen pair.
            pairRows.appendChild(row);
        }
        // No cross-title subtraction, rounding or inferred identity matching.
        const weeklyChanges = [leftId, rightId].map(id => {
            const row = rowBySeries.get(id);
            const card = bySeries.get(id);
            return signedWeeklyChanges(checkedWeeklyCells(
                id, Array.from(row.querySelectorAll("td")), card.dataset.delta2).slice(0, 5));
        });
        const changeHeads = pairChanges.querySelectorAll("thead th");
        changeHeads[1].textContent = "First: " +
            rowBySeries.get(leftId).querySelector("th a").textContent;
        changeHeads[2].textContent = "Second: " +
            rowBySeries.get(rightId).querySelector("th a").textContent;
        for (let week = 0; week < 5; week++) {
            const tr = document.createElement("tr");
            const dateCell = document.createElement("th");
            dateCell.scope = "row";
            dateCell.textContent = weekHeaders[week].dataset.weekStart + " – " +
                weekHeaders[week].dataset.weekEnd + " UTC";
            tr.append(dateCell);
            for (const series of weeklyChanges) {
                const valueCell = document.createElement("td");
                valueCell.textContent = series[week];
                tr.append(valueCell);
            }
            pairChangesBody.append(tr);
        }
        pairChanges.hidden = false;
        const shareUrl = new URL(link.href);
        shareUrl.hash = "pair-compare";
        shareUrl.searchParams.set("af_left", leftId);
        shareUrl.searchParams.set("af_right", rightId);
        pairShare.href = shareUrl.toString();
        try {
            drawPairDailyCharts([leftId, rightId]);
        } catch (error) {
            pairCharts.textContent = "Daily charts unavailable: exact dates or counts did not reconcile. " +
                "Use the full source tables below; no substitute history is shown.";
            pairCharts.hidden = false;
        }
        pairStatus.textContent =
            "Two title-scoped histories for the same five complete UTC weeks. " +
            "This does not establish cross-edition entity equivalence or a cause.";
    }
    function csvCell(value, protectFormula) {
        // Guard formula-leading titles, including whitespace prefixes. Keep exact
        // request-count strings as text; never round through JavaScript Number.
        let raw = String(value).replace(/[\r\n\t]/g, " ");
        if (protectFormula && /^[\s\u200b-\u200d\u2060\ufeff]*[=+\-@\u2212]/u.test(raw)) raw = "'" + raw;
        return '"' + raw.replace(/"/g, '""') + '"';
    }
    function countText(value) {
        const raw = String(value).trim();
        if (!/^(?:0|[1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+)$/.test(raw))
            throw new Error("invalid exact weekly request count");
        return raw.replace(/,/g, "");
    }
    function deltaText(value, expected2) {
        // Fail closed on noncanonical grouping and on changed DOM values.
        // Never export a plausible but wrong delta alongside retained counts.
        const raw = String(value).trim().replace(/^\u2212/, "-");
        if (!/^[+-]?(?:0|[1-9]\d*|[1-9]\d{0,2}(?:,\d{3})+)(?:\.5)?$/.test(raw))
            throw new Error("invalid exact baseline delta");
        const canonical = raw.replace(/,/g, "");
        const magnitude = canonical.replace(/^[+-]/, "");
        const doubled = BigInt(magnitude.split(".")[0]) * 2n +
            (magnitude.endsWith(".5") ? 1n : 0n);
        if ((canonical.startsWith("-") ? -doubled : doubled) !== BigInt(expected2))
            throw new Error("mismatched exact baseline delta");
        return canonical;
    }
    function exactDailyRows(id) {
        // The 35 visible exact-source rows are a second, dated observation
        // of the five weekly totals; missing/reordered dates fail closed.
        const article = document.getElementById(id);
        const sourceRows = article && Array.from(article.querySelectorAll(".scroll table tbody tr"));
        if (!sourceRows || sourceRows.length !== 35)
            throw new Error("incomplete exact daily history");
        const end = snapshot.dataset.end;
        if (!/^\d{4}-\d{2}-\d{2}$/.test(end))
            throw new Error("invalid observation end");
        const lastDay = Date.parse(end + "T00:00:00Z");
        if (!Number.isFinite(lastDay) ||
            new Date(lastDay).toISOString().slice(0, 10) !== end)
            throw new Error("invalid UTC end date");
        return sourceRows.map((sourceRow, day) => {
            const cells = sourceRow.children;
            if (cells.length !== 2 || cells[0].tagName !== "TH" ||
                cells[1].tagName !== "TD")
                throw new Error("invalid exact daily row");
            const expectedDay = new Date(lastDay - (34 - day) * 86400000)
                .toISOString().slice(0, 10);
            if (cells[0].textContent.trim() !== expectedDay)
                throw new Error("missing, duplicate or misaligned UTC date");
            return [expectedDay, countText(cells[1].textContent)];
        });
    }
    function checkedWeeklyCells(id, cells, expected2) {
        const daily = exactDailyRows(id);
        const totals = [0n, 0n, 0n, 0n, 0n];
        daily.forEach(([day, count], index) => {
            totals[Math.floor(index / 7)] += BigInt(count);
        });
        const shown = cells.slice(0, 5).map(cell => countText(cell.textContent));
        if (cells.length !== 6 || shown.length !== 5 ||
            shown.some((count, index) => BigInt(count) !== totals[index]))
            throw new Error("weekly/daily evidence mismatch");
        const baseline = totals.slice(0, 4).sort((a, b) => a < b ? -1 : a > b ? 1 : 0);
        if (2n * totals[4] - baseline[1] - baseline[2] !== BigInt(expected2))
            throw new Error("weekly delta does not match daily evidence");
        return [...shown, deltaText(cells[5].textContent, expected2)];
    }
    function downloadSubjectCoverageCsv() {
        // The static table covers ALL selected titles, independent of active filters.
        // Reconcile it with each exact 35-day history before exporting counts.
        const table = document.getElementById("subject-change-coverage");
        const sourceRows = table && Array.from(table.querySelectorAll("tbody tr"));
        if (!sourceRows || !sourceRows.length || sourceRows.length > cards.length)
            throw new Error("missing selected-subject coverage");
        const countsBySubject = new Map();
        for (const card of cards) {
            const id = card.dataset.series;
            const source = rowBySeries.get(id);
            const editionName = card.dataset.edition;
            const subjectName = card.dataset.subject;
            if (!source || !subjectName ||
                !["en.wikipedia", "ru.wikipedia"].includes(editionName))
                throw new Error("missing selected-subject source identity");
            // The displayed sign is valid only if all daily observations
            // reproduce the five weekly totals and exact median difference.
            const verified = checkedWeeklyCells(
                id, Array.from(source.querySelectorAll("td")), card.dataset.delta2);
            // Derive the second measure from verified daily-source weekly totals;
            // the display-only card's week-step is not an authoritative input.
            const step = BigInt(verified[4]) - BigInt(verified[3]);
            if (step !== BigInt(card.dataset.weekStep))
                throw new Error("selected-subject week-step evidence mismatch");
            const delta = BigInt(card.dataset.delta2);
            const counts = countsBySubject.get(subjectName) ||
                [0n, 0n, 0n, 0n, 0n, 0n, 0n, 0n, 0n];
            counts[0] += 1n;
            counts[editionName === "en.wikipedia" ? 1 : 2] += 1n;
            counts[delta > 0n ? 3 : delta < 0n ? 4 : 5] += 1n;
            counts[step > 0n ? 6 : step < 0n ? 7 : 8] += 1n;
            countsBySubject.set(subjectName, counts);
        }
        if (countsBySubject.size !== sourceRows.length)
            throw new Error("incomplete selected-subject rows");
        const headings = [
            "dataset_sha256", "method_version", "observation_end_utc", "subject",
            "selected", "en", "ru", "increase", "decrease", "no_change",
            "week_gain", "week_drop", "week_no_change"
        ];
        const lines = [headings.map(value => csvCell(value, false)).join(",")];
        const seen = new Set();
        for (const row of sourceRows) {
            const anchor = row.querySelector("th a[data-filter-subject]");
            const name = anchor && anchor.dataset.filterSubject;
            const expected = countsBySubject.get(name);
            const cells = Array.from(row.querySelectorAll("td"));
            if (!name || !expected || seen.has(name) || cells.length !== 9)
                throw new Error("invalid subject coverage row");
            const actual = cells.map(cell => countText(cell.textContent));
            if (actual.some((value, index) => BigInt(value) !== expected[index]))
                throw new Error("selected-subject evidence mismatch");
            seen.add(name);
            const values = [
                snapshot.dataset.dataset, snapshot.dataset.method, snapshot.dataset.end,
                name, ...actual
            ];
            lines.push(values.map((value, index) => csvCell(value, index < 4)).join(","));
        }
        if (seen.size !== countsBySubject.size || lines.length !== seen.size + 1)
            throw new Error("incomplete subject coverage export");
        saveCsv(lines, "dayflare-subject-coverage-");
        return seen.size;
    }
    function checkedWeekHeaders() {
        // Weekly CSV dates must be the five exact seven-day UTC intervals
        // ending at the immutable snapshot observation date. Syntactically
        // valid but shifted, repeated or reordered headings are not evidence.
        const end = snapshot.dataset.end || "";
        if (weekHeaders.length !== 5 || !/^\d{4}-\d{2}-\d{2}$/.test(end))
            throw new Error("missing canonical UTC week boundaries");
        const finalDay = Date.parse(end + "T00:00:00Z");
        if (!Number.isFinite(finalDay) ||
            new Date(finalDay).toISOString().slice(0, 10) !== end)
            throw new Error("invalid UTC observation end");
        return weekHeaders.map((header, week) => {
            const firstDay = finalDay - (34 - week * 7) * 86400000;
            const start = new Date(firstDay).toISOString().slice(0, 10);
            const stop = new Date(firstDay + 6 * 86400000).toISOString().slice(0, 10);
            if (header.dataset.weekStart !== start || header.dataset.weekEnd !== stop)
                throw new Error("weekly CSV dates do not match source observation window");
            return [start, stop];
        });
    }
    function downloadPairChangeCsv(ids) {
        // Pair export remains a two-title, independently selected format.
        if (ids.length !== 2 || ids[0] === ids[1] ||
            ids.some(id => !bySeries.has(id) || !rowBySeries.has(id)))
            throw new Error("invalid pair identity");
        const lines = weekChangeLines(ids);
        saveCsv(lines, "dayflare-pair-week-changes-");
    }
    function weekChangeLines(ids) {
        // Common exact, source-reconciled rows for pair and filtered-cohort exports.
        // Never coerce large request totals through Number or infer a first-week zero.
        if (!ids.length || ids.length > rowBySeries.size ||
            new Set(ids).size !== ids.length ||
            weekHeaders.length !== 5 ||
            ids.some(id => !bySeries.has(id) || !rowBySeries.has(id)))
            throw new Error("invalid selected title histories");
        const verifiedWeeks = checkedWeekHeaders();
        const headings = [
            "dataset_sha256", "method_version", "observation_end_utc",
            "snapshot_series_key", "edition", "title", "subject",
            "utc_week_start", "utc_week_end", "weekly_requests",
            "change_from_prior_week_requests"
        ];
        const lines = [headings.map(value => csvCell(value, false)).join(",")];
        for (const id of ids) {
            const source = rowBySeries.get(id);
            const card = bySeries.get(id);
            const title = source && source.querySelector("th a");
            if (!title) throw new Error("missing selected title");
            // Five weekly values and the median delta are checked against all
            // 35 exact UTC daily source rows before emitting ANY output.
            const counts = checkedWeeklyCells(
                id, Array.from(source.querySelectorAll("td")),
                card.dataset.delta2).slice(0, 5).map(value => BigInt(value));
            for (let week = 0; week < 5; week++) {
                const change = week === 0 ? "" : (counts[week] - counts[week - 1]).toString();
                const signed = change && !change.startsWith("-") && change !== "0"
                    ? "+" + change : change;
                const columns = [
                    snapshot.dataset.dataset, snapshot.dataset.method, snapshot.dataset.end,
                    id, card.dataset.edition, title.textContent, card.dataset.subject,
                    verifiedWeeks[week][0], verifiedWeeks[week][1],
                    counts[week].toString(), signed
                ];
                lines.push(columns.map((value, index) => csvCell(value, index < 7)).join(","));
            }
        }
        if (lines.length !== 1 + ids.length * 5)
            throw new Error("incomplete weekly changes");
        return lines;
    }
    function downloadVisibleWeekChangesCsv(ids) {
        const lines = weekChangeLines(ids);
        saveCsv(lines, "dayflare-visible-week-changes-");
        return ids.length;
    }
    function downloadCsv(selected, filenamePrefix) {
        if (!selected.length) return;
        const verifiedWeeks = checkedWeekHeaders();
        const headings = [
            "dataset_sha256", "method_version", "observation_end_utc",
            "snapshot_series_key", "edition", "title", "subject",
            ...verifiedWeeks.map(([start, stop]) => start + "_to_" +
                                 stop + "_requests"),
            "last_week_minus_four_week_median_requests"
        ];
        const lines = [headings.map(value => csvCell(value, false)).join(",")];
        for (const row of selected) {
            const card = bySeries.get(row.dataset.series);
            const cells = Array.from(row.querySelectorAll("td"));
            const title = row.querySelector("th a");
            if (!card || !title || cells.length !== 6)
                throw new Error("incomplete comparison row");
            const columns = [
                snapshot.dataset.dataset, snapshot.dataset.method, snapshot.dataset.end,
                row.dataset.series, card.dataset.edition, title.textContent,
                card.dataset.subject,
                ...checkedWeeklyCells(row.dataset.series, cells, card.dataset.delta2)
            ];
            if (columns.length !== headings.length)
                throw new Error("incompatible comparison schema");
            // Metadata/title are untrusted text; week counts and signed delta
            // were strictly parsed as numeric strings and must stay numeric.
            lines.push(columns.map((value, index) => csvCell(value, index < 7)).join(","));
        }
        saveCsv(lines, filenamePrefix);
        return selected.length;
    }
    function saveCsv(lines, filenamePrefix) {
        const bytes = "\ufeff" + lines.join("\r\n") + "\r\n";
        const blobUrl = URL.createObjectURL(new Blob([bytes], {type: "text/csv;charset=utf-8"}));
        const anchor = document.createElement("a");
        anchor.href = blobUrl;
        anchor.download = filenamePrefix + snapshot.dataset.dataset.slice(0, 12) + ".csv";
        anchor.hidden = true;
        document.body.appendChild(anchor);
        try {
            anchor.click();
        } finally {
            anchor.remove();
            setTimeout(() => URL.revokeObjectURL(blobUrl), 5000);
        }
    }
    function downloadDailyCsv(ids, filenamePrefix) {
        // A bounded filtered set of retained exact daily histories;
        // never substitute missing dates with zero or infer equivalence.
        if (ids.length < 1 || ids.length > cards.length ||
            new Set(ids).size !== ids.length ||
            ids.some(id => !rowBySeries.has(id)))
            throw new Error("invalid selected title history");
        const end = snapshot.dataset.end;
        const headers = ["dataset_sha256", "method_version", "observation_end_utc",
                         "snapshot_series_key", "edition", "title", "subject",
                         "utc_date", "daily_requests"];
        const lines = [headers.map(cell => csvCell(cell, false)).join(",")];
        for (const id of ids) {
            const card = bySeries.get(id);
            const row = rowBySeries.get(id);
            const title = row && row.querySelector("th a");
            if (!card || !title)
                throw new Error("incomplete exact daily history");
            for (const [expectedDay, count] of exactDailyRows(id)) {
                const columns = [snapshot.dataset.dataset, snapshot.dataset.method,
                                 end, id, card.dataset.edition, title.textContent,
                                 card.dataset.subject, expectedDay, count];
                lines.push(columns.map((value, index) => csvCell(value, index < 8)).join(","));
            }
        }
        if (lines.length !== 1 + ids.length * 35)
            throw new Error("incomplete daily export");
        saveCsv(lines, filenamePrefix);
    }
    function changed() {
        csvStatus.textContent = "";
        visibleDailyStatus.textContent = "";
        visibleChangesStatus.textContent = "";
        warning.hidden = true;
        update();
        renderPair();
    }
    if (csvSupported) {
        if (subjectCsvButton && subjectCsvStatus) {
            subjectCsvButton.hidden = false;
            subjectCsvButton.addEventListener("click", () => {
                try {
                    const count = downloadSubjectCoverageCsv();
                    subjectCsvStatus.textContent = "CSV prepared for " + count +
                        " selected subjects. This sample is not Wikipedia-wide.";
                } catch (error) {
                    subjectCsvStatus.textContent =
                        "Subject CSV unavailable: selected coverage or exact daily evidence did not reconcile. Use the static table above.";
                }
            });
        }
        csvButton.hidden = false;
        visibleDailyButton.hidden = false;
        visibleChangesButton.hidden = false;
        csvButton.addEventListener("click", () => {
            try {
                const selected = Array.from(compareBody.querySelectorAll("tr"))
                    .filter(row => !row.hidden);
                const count = downloadCsv(selected, "dayflare-weekly-");
                if (count)
                    csvStatus.textContent = "CSV prepared for " + count +
                        " selected title histories. Your browser handles saving the file.";
            } catch (error) {
                csvStatus.textContent =
                    "CSV unavailable: an exact comparison value was invalid. Use the table below.";
            }
        });
        visibleChangesButton.addEventListener("click", () => {
            try {
                const visibleCards = Array.from(cardsContainer.querySelectorAll(".card"))
                    .filter(card => !card.hidden);
                const ids = Array.from(compareBody.querySelectorAll("tr"))
                    .filter(row => !row.hidden).map(row => row.dataset.series);
                if (!ids.length || ids.length !== visibleCards.length ||
                    ids.some((id, index) => id !== visibleCards[index].dataset.series))
                    throw new Error("visible series mismatch");
                const count = downloadVisibleWeekChangesCsv(ids);
                visibleChangesStatus.textContent = "Week-to-week CSV prepared for " + count +
                    " visible title histories, five complete UTC weeks each. " +
                    "The first week's change is unavailable, not zero.";
            } catch (error) {
                visibleChangesStatus.textContent =
                    "Week-to-week CSV unavailable: visible selection or exact source evidence did not reconcile.";
            }
        });
        visibleDailyButton.addEventListener("click", () => {
            try {
                const visibleCards = Array.from(cardsContainer.querySelectorAll(".card"))
                    .filter(card => !card.hidden);
                const ids = Array.from(compareBody.querySelectorAll("tr"))
                    .filter(row => !row.hidden).map(row => row.dataset.series);
                // The table and cards must represent the same filtered, sorted
                // identities. Matching counts alone would leak the wrong title.
                if (!ids.length || ids.length !== visibleCards.length ||
                    ids.some((id, index) => id !== visibleCards[index].dataset.series))
                    throw new Error("visible series mismatch");
                downloadDailyCsv(ids, "dayflare-visible-daily-");
                visibleDailyStatus.textContent = "Daily CSV prepared for " + ids.length +
                    " visible title histories, each with 35 exact UTC dates. " +
                    "Your browser handles saving the file.";
            } catch (error) {
                visibleDailyStatus.textContent =
                    "Daily CSV unavailable: incomplete, misaligned or invalid exact daily evidence. " +
                    "Use the individual source tables below.";
            }
        });
        pairCsvButton.addEventListener("click", () => {
            if (pairOutput.hidden || pairLeft.value === pairRight.value ||
                !rowBySeries.has(pairLeft.value) || !rowBySeries.has(pairRight.value)) return;
            try {
                // Export only the exact selected pair, independently of discovery filters.
                // Fail closed if the DOM no longer matches the selected series.
                const rows = Array.from(pairRows.querySelectorAll("tr"));
                if (rows.length !== 2 || rows[0].dataset.series !== pairLeft.value ||
                    rows[1].dataset.series !== pairRight.value)
                    throw new Error("pair rows mismatch");
                downloadCsv(rows, "dayflare-pair-");
                pairCsvStatus.textContent = "Pair CSV prepared for the 2 selected " +
                    "title histories. Your browser handles saving the file.";
            } catch (error) {
                pairCsvStatus.textContent =
                    "Pair CSV unavailable: an exact comparison value was invalid. Use the table above.";
            }
        });
        pairChangeCsvButton.addEventListener("click", () => {
            if (pairOutput.hidden) return;
            try {
                const rows = Array.from(pairRows.querySelectorAll("tr"));
                if (rows.length !== 2 || rows[0].dataset.series !== pairLeft.value ||
                    rows[1].dataset.series !== pairRight.value)
                    throw new Error("pair display/selector mismatch");
                downloadPairChangeCsv([pairLeft.value, pairRight.value]);
                pairChangeCsvStatus.textContent =
                    "Exact weekly-change CSV prepared for 2 titles and 5 complete UTC weeks each.";
            } catch (error) {
                pairChangeCsvStatus.textContent =
                    "Weekly-change CSV unavailable: invalid or incomplete paired source evidence.";
            }
        });
        pairDailyCsvButton.addEventListener("click", () => {
            if (pairOutput.hidden) return;
            try {
                downloadDailyCsv([pairLeft.value, pairRight.value], "dayflare-pair-daily-");
                pairDailyCsvStatus.textContent = "Daily CSV prepared: 35 aligned UTC dates " +
                    "for each of the two selected title histories.";
            } catch (error) {
                pairDailyCsvStatus.textContent =
                    "Daily CSV unavailable: incomplete, misaligned or invalid exact daily evidence. " +
                    "Use the source tables below.";
            }
        });
    }
    // Export a single title without requiring an unrelated second title.
    // With JavaScript off the exact daily table remains readable.
    if (csvSupported) {
        for (const button of document.querySelectorAll(".detail-daily-csv")) {
            const article = button.closest("article");
            const status = button.parentElement.querySelector(".detail-daily-csv-status");
            if (!article || !status) continue;
            button.hidden = false;
            button.addEventListener("click", () => {
                try {
                    const id = button.dataset.series;
                    if (!id || article.id !== id || !rowBySeries.has(id))
                        throw new Error("invalid exact title identity");
                    downloadDailyCsv([id], "dayflare-title-daily-");
                    status.textContent = "Daily CSV prepared: 35 exact UTC dates for this title. " +
                        "Your browser handles saving the file.";
                } catch (error) {
                    status.textContent = "Daily CSV unavailable: invalid title, date or exact " +
                        "daily evidence. Use the table below.";
                }
            });
        }
    }
    // A discovery card is an accessible shortcut to the existing exact pair
    // comparator. It never guesses a related page or cross-edition identity.
    for (const action of document.querySelectorAll(".card-pair, .detail-pair")) {
        action.addEventListener("click", event => {
            const card = action.closest(".card");
            const detail = action.closest('article[id^="detail-"]');
            const id = card ? card.dataset.series : (detail && detail.id);
            if (!bySeries.has(id)) return;
            // Both native anchors must target their own exact evidence row.
            if (action.getAttribute("href") !== "#compare-" + id) return;
            // Native fragment navigation happens after click listeners and can
            // steal keyboard focus. Keep the URL/history and focus explicit.
            event.preventDefault();
            pairLeft.value = id;
            if (pairRight.value === id) pairRight.value = "";
            renderPair();
            if (location.hash !== "#pair-compare")
                history.pushState(null, "", "#pair-compare");
            pairRight.focus();
        });
    }
    pairLeft.addEventListener("change", renderPair);
    pairRight.addEventListener("change", renderPair);
    pairForm.addEventListener("reset", () => setTimeout(renderPair, 0));
    pairForm.hidden = false;
    // Reuse the same exact five-week column dates and median-delta heading.
    document.querySelector("#pair-table thead").appendChild(
        document.querySelector("#compare-table thead tr").cloneNode(true));
    // Progressive subject discovery: retain the native example target for
    // no-JS/modified clicks, but scope all selected histories on an ordinary click.
    // Never infer category coverage beyond the selected cohort.
    for (const anchor of document.querySelectorAll(
            "#subject-change-coverage a[data-filter-subject]")) {
        anchor.addEventListener("click", event => {
            if (event.defaultPrevented || event.button !== 0 || event.ctrlKey ||
                event.metaKey || event.shiftKey || event.altKey) return;
            const chosen = anchor.dataset.filterSubject;
            const fallback = anchor.getAttribute("href");
            if (!Array.from(subject.options).some(option => option.value === chosen) ||
                !cards.some(card => card.dataset.subject === chosen &&
                            fallback === "#" + card.dataset.series)) return;
            event.preventDefault();
            query.value = "";
            edition.value = "all";
            subject.value = chosen;
            order.value = "editorial";
            change.value = "all";
            stepDirection.value = "all";
            changed();
            // The link generated by update() includes this dataset's identity;
            // callers can copy it instead of inheriting stale query state.
            document.getElementById("overview").scrollIntoView();
            subject.focus({preventScroll: true});
        });
    }
    form.addEventListener("input", changed);
    form.addEventListener("change", changed);
    form.addEventListener("submit", event => event.preventDefault());
    form.addEventListener("reset", () => setTimeout(changed, 0));
    form.hidden = false;
    link.hidden = false;
    update();
    renderPair();
    if (invalid) {
        warning.hidden = false;
        warning.textContent = "This filtered link is invalid or belongs to a different dataset. Showing all selected histories; no substitute was loaded.";
    }
})();"""


_AGE_SCRIPT = r"""(function () {
    "use strict";
    const age = document.getElementById("atlas-observation-age");
    if (!age) return;
    const observedEnd = age.dataset.observedEnd || "";
    function unavailable() {
        age.textContent = "Age unavailable (device clock or observation date mismatch). Archived, not live.";
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(observedEnd)) { unavailable(); return; }
    const observedMs = Date.parse(observedEnd + "T00:00:00Z");
    if (!Number.isFinite(observedMs) ||
        new Date(observedMs).toISOString().slice(0, 10) !== observedEnd) {
        unavailable();
        return;
    }
    const now = new Date();
    const todayMs = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
    const days = (todayMs - observedMs) / 86400000;
    if (!Number.isSafeInteger(days) || days < 0) { unavailable(); return; }
    age.textContent = "That was " + days + " complete UTC calendar day" +
        (days === 1 ? "" : "s") + " ago (according to your device clock). Archived, not live.";
})();"""

def render_html(candidate: dict, seed: dict, proof: dict, *, historical_edition: bool = False,
                source_feedback: bool = False) -> bytes:
    """Render *already-verified* source inputs; caller enforces byte-bound proof."""
    by_id = {(x["project"], x["page_id"]): x["subject"] for x in seed["pages"]}
    rows = candidate["series"]
    first = date.fromisoformat(candidate["observation_end"]) - timedelta(days=34)
    end = candidate["observation_end"]
    observed = first.isoformat() + " – " + end
    synthetic = proof["provenance_status"] == "synthetic_injected_not_upstream_evidence"
    if historical_edition and proof["provenance_status"] != "runtime_reported_transport_not_independently_authenticated":
        raise ValueError("historical edition requires retained real-source evidence")
    status = ("HISTORICAL SNAPSHOT — UPSTREAM ORIGIN NOT INDEPENDENTLY VERIFIED"
              if historical_edition else
              "SYNTHETIC TEST DATA — NOT WIKIPEDIA EVIDENCE" if synthetic else
              "LOCAL EVIDENCE — UPSTREAM ORIGIN NOT INDEPENDENTLY VERIFIED")
    base = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<meta name="color-scheme" content="dark">',
        ('<title>Dayflare · dated attention atlas (historical snapshot)</title>' if historical_edition
         else '<title>Dayflare · dated attention atlas (local preview)</title>'),
        '<style>',
        ':root{color-scheme:dark;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;',
        'background:#091527;color:#f6f7fa;line-height:1.55}*{box-sizing:border-box}',
        'body{margin:0}a{color:#8be6e2;text-underline-offset:.18em}',
        'a:focus-visible,summary:focus-visible{outline:3px solid #ffca7f;outline-offset:4px}',
        '.skip{position:absolute;top:-5rem;left:1rem;background:#f5f5f1;color:#071627;padding:.7rem}',
        '.skip:focus{top:.75rem;z-index:5;max-width:calc(100% - 2rem)}.wrap{width:min(1160px,calc(100% - 2rem));margin:auto}',
        'header{padding:4.5rem 0 2.4rem;background:linear-gradient(130deg,#143957,#0a1c32 75%);',
        'border-bottom:1px solid #3c566c}.eyebrow{font-size:.82rem;text-transform:uppercase;',
        'letter-spacing:.13em;color:#8be6e2;font-weight:750}',
        'h1{font-size:clamp(2.2rem,6vw,4rem);line-height:1.12;margin:.5rem 0}',
        '.lead{font-size:clamp(1.05rem,2.4vw,1.3rem);max-width:65ch;color:#e1e8f0}',
        '.hero-action{display:inline-flex;align-items:center;justify-content:center;min-height:44px;',
        'padding:.7rem 1rem;border-radius:.65rem;background:#8be6e2;color:#062033;',
        'font-weight:800;text-decoration:none;margin:.25rem 0 0;max-width:100%;text-align:center}',
        '.hero-action:focus-visible{outline:3px solid #ffca7f;outline-offset:4px}',
        '.save-snapshot{display:inline-flex;align-items:center;min-height:44px;',
        'padding:.55rem .85rem;border:1px solid #84a8c3;border-radius:.6rem;',
        'color:#e3f4ff;font-weight:750;text-decoration:none;max-width:100%}',
        '.save-snapshot:focus-visible{outline:3px solid #ffca7f;outline-offset:4px}',
        '.print-note{max-width:66ch;color:#cadceb;font-size:.9rem;margin:.4rem 0 0}.save-note{max-width:66ch;color:#cadceb;font-size:.9rem;margin:.2rem 0}',
        '.print-cohort-note{display:none}',
        '.warning{padding:.8rem 1rem;border:1px solid #ffe6ac;border-left:5px solid #ffbe63;',
        'background:#352b26;color:#fff3dc;border-radius:.45rem;margin:1.5rem 0}',
        '.metadata{display:flex;gap:.8rem 2rem;flex-wrap:wrap;color:#e6edf7;font-size:.95rem}',
        '.archive-age{margin:1.1rem 0 0;padding:.65rem .9rem;background:#152a42;',
        'border:1px solid #58748a;border-left:4px solid #8be6e2;border-radius:.45rem;color:#f4f8fc}',
        'main{padding:2rem 0 5rem}h2{font-size:clamp(1.5rem,3vw,2rem);margin:2.1rem 0 1rem}',
        '.muted{color:#c7d5e4}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));',
        'gap:1rem;margin:1.4rem 0 2rem}.card,article{background:#12253b;border:1px solid #3b5970;',
        'border-radius:1rem;padding:1.2rem}.card h3{font-size:1.2rem;line-height:1.35;margin:.3rem 0;overflow-wrap:anywhere}',
        '.latest-week-step{color:#dbe8f6;font-size:.92rem;font-variant-numeric:tabular-nums;}',

        '.spotlights{margin:0 0 2rem}.spotlight-grid{display:grid;',
        'grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:1rem}',
        '.spotlight{display:flex;flex-direction:column;gap:.4rem;padding:1.1rem;',
        'background:#102d40;color:#f6f7fa;border:2px solid #5d879c;border-radius:.85rem;',
        'text-decoration:none;min-height:140px}',
        '.spotlight strong{font-size:1.22rem;overflow-wrap:anywhere}',
        '.spotlight-number{font-variant-numeric:tabular-nums;font-weight:750;color:#f9e1a2}',
        '.spotlight-context{font-size:.92rem;color:#dce9f4;font-variant-numeric:tabular-nums}',
        '.spotlight:focus-visible{outline:3px solid #ffca7f;outline-offset:4px}',
        '.spotlight-empty{background:#202c3b;color:#e6edf7}',
        '.subject-examples{display:flex;gap:.65rem;flex-wrap:wrap;margin:1rem 0 1.5rem}',
        '.subject-example{display:flex;flex:1 1 170px;flex-direction:column;gap:.25rem;',
        'min-width:min(100%,190px);padding:.8rem;border:1px solid #5d879c;',
        'border-radius:.7rem;background:#122a42;color:#f6f7fa;text-decoration:none}',
        '.subject-example strong{overflow-wrap:anywhere}',
        '.subject-example:focus-visible{outline:3px solid #ffca7f;outline-offset:4px}',
        '.subject-signal-overview{margin:1rem 0 1.35rem}',
        '.subject-signal-list{list-style:none;display:grid;grid-template-columns:',
        'repeat(auto-fit,minmax(min(100%,17rem),1fr));gap:.75rem;padding:0;margin:.7rem 0}',
        '.signal-item{min-width:0;border:1px solid #41637a;border-radius:.7rem;',
        'background:#132941;padding:.8rem}',
        '.signal-label{display:block;font-weight:750;overflow-wrap:anywhere}',
        '.signal-counts,.signal-step-counts{display:block;font-size:.85rem;color:#e2edf7;',
        'font-variant-numeric:tabular-nums;line-height:1.5}',
        '.signal-step-counts{margin-top:.18rem;color:#bde5f0}',
        '.signal-track{display:flex;height:.85rem;border-radius:.3rem;overflow:hidden;',
        'background:#25415b;margin:.5rem 0 .1rem}',
        '.signal-up{background:#59d4aa}.signal-down{background:#ffb76d}',
        '.signal-even{background:#a8b8d0}',
        '.subject-coverage-scroll{margin:.5rem 0 1.5rem}',
        '.subject-scroll-note{display:none;color:#e2edf7;font-size:.92rem;margin:.6rem 0 .2rem}',
        '#subject-change-coverage thead th:first-child{position:sticky;left:0;z-index:2;',
        'background:#223b53;box-shadow:2px 0 #58748a}',
        '#subject-change-coverage tbody th:first-child{position:sticky;left:0;z-index:1;',
        'background:#102238;box-shadow:2px 0 #58748a}',
        '#subject-change-coverage tbody tr:nth-child(even) th:first-child{background:#1a3047}',
        '#subject-change-coverage tbody tr:hover th:first-child{background:#25445c}',
        '@media(max-width:560px){.subject-scroll-note{display:block}',
        '#subject-change-coverage th:first-child{min-width:8.5rem;max-width:8.5rem;white-space:normal}}',
        '.badge{font-size:.8rem;letter-spacing:.05em;text-transform:uppercase;color:#aee7d7}',
        '.number{font-variant-numeric:tabular-nums;font-size:1.65rem;font-weight:800;margin:.3rem 0}',
        '.stat{font-variant-numeric:tabular-nums;color:#f1e5b7}',
        '.daily-rise{font-size:.9rem;line-height:1.5;color:#dce9f4;overflow-wrap:anywhere}',
        '.daily-rise a{display:inline-flex;align-items:center;min-height:44px;',
        'max-width:100%;font-weight:750}',
        '.daily-rise a:focus-visible{outline:3px solid #ffca7f;outline-offset:3px}',
        '.week-bars{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));',
        'gap:.4rem;margin:.9rem 0 .2rem}',
        '.week-bar{display:flex;flex-direction:column;gap:.2rem;min-width:0}',
        '.bar-track{display:flex;align-items:flex-end;height:3.4rem;background:#203d54;',
        'border:1px solid #425f78;border-radius:.25rem;overflow:hidden}',
        '.bar-fill{display:block;width:100%;background:#8be6e2}',
        '.bar-index{text-align:center;font-size:.76rem;color:#d3e2ee}',
        '.chart-note{font-size:.84rem;margin:.15rem 0 .8rem;color:#d3e2ee}',
        '.detail-weeks ol{display:grid;gap:.45rem;margin:.7rem 0;padding-left:1.6rem;',
        'font-variant-numeric:tabular-nums}',
        '.detail-weeks summary:focus-visible{outline:3px solid #ffca7f;outline-offset:3px}',
        '.detail-weeks .week-step{display:block;color:#bfd9e9;font-size:.88rem;line-height:1.5}',
        '.daily-curve{margin:1rem 0;padding:.7rem 1rem;background:#102c43;',
        'border:1px solid #41637a;border-radius:.7rem}',
        '.daily-curve svg{display:block;width:100%;height:auto;max-height:9rem}',
        '.daily-zero{stroke:#7d9eb3;stroke-width:1.5}',
        '.daily-line{fill:none;stroke:#8be6e2;stroke-width:3;stroke-linejoin:round;stroke-linecap:round}',
        '.daily-curve figcaption{font-size:.9rem;color:#e2edf7;line-height:1.45}',
        '.daily-peak-jump{display:inline-flex;align-items:center;min-height:44px;',
        'max-width:100%;overflow-wrap:anywhere;font-weight:750}',
        'article .scroll table tbody tr:target{outline:3px solid #ffca7f;',
        'outline-offset:-3px;background:#25445e;scroll-margin-top:1rem}',
        '.share-action{margin:.6rem 0 0;font-weight:650}',
        '.current-context a,.page-id-context a{display:inline-block;max-width:100%;min-height:44px;'
        'padding:.55rem .8rem;border:1px solid #7b93ab;border-radius:.5rem;'
        'font-weight:700;text-decoration:none}',
        '.page-id-context{margin:.4rem 0 .9rem}',
        '.detail-share{margin:.75rem 0 1rem}',
        '.detail-share a{display:inline-flex;align-items:center;min-height:44px;padding:.55rem .8rem;',
        'border:1px solid #7b93ab;border-radius:.5rem;font-weight:750;text-decoration:none}',
        '.detail-share a:focus-visible{outline:3px solid #ffca7f;outline-offset:3px}',
        '.card-pair{display:inline-flex;align-items:center;min-height:44px;padding:.55rem .8rem;',
        'max-width:100%;border:1px solid #7b93ab;border-radius:.5rem;font-weight:750;text-decoration:none}',
        '.card-pair:focus-visible{outline:3px solid #ffca7f;outline-offset:3px}',
        '.detail-pair{display:inline-flex;align-items:center;min-height:44px;padding:.55rem .8rem;',
        'max-width:100%;border:1px solid #7b93ab;border-radius:.5rem;font-weight:750;text-decoration:none}',
        '.detail-pair:focus-visible{outline:3px solid #ffca7f;outline-offset:3px}',
        '.share-restore{display:none;padding:1.2rem;margin:1rem 0;border:2px solid #8be6e2;',
        'background:#19354c;border-radius:.75rem}.share-restore:target{display:block}',
        '.scroll{overflow-x:auto;max-width:100%;border:1px solid #3b5970;border-radius:.7rem;',
        'background:#102238;margin:.8rem 0 1.5rem}table{border-collapse:collapse;width:100%;',
        'font-variant-numeric:tabular-nums;font-size:.95rem}th,td{padding:.7rem .8rem;text-align:right;',
        'border-bottom:1px solid #2c455d;white-space:nowrap}th:first-child,td:first-child{text-align:left}',
        'thead{background:#223b53}tbody tr:nth-child(even){background:#1a3047}',
        'tbody tr:hover{background:#25445c}',
        '#compare-table tbody tr:target{outline:3px solid #ffca7f;outline-offset:-3px;',
        'background:#25445c;scroll-margin-top:1rem}',
        'caption{text-align:left;padding:.8rem;white-space:normal;',
        'color:#e2edf7}article{margin:1.5rem 0}article h3{font-size:1.5rem;margin:.2rem 0;overflow-wrap:anywhere}',
        'article .metrics{display:flex;gap:1.5rem;flex-wrap:wrap;margin:1rem 0}',
        '.metrics p{margin:.2rem 0}details{border:1px solid #41637a;border-radius:.55rem;',
        'padding:.6rem .8rem;margin:1rem 0;overflow-wrap:anywhere}',
        'summary{cursor:pointer;font-weight:700;min-height:2rem}',
        '.source{overflow-wrap:anywhere}footer{overflow-wrap:anywhere;border-top:1px solid #3b5970;',
        'padding:2rem 0;color:#c7d5e4}small{font-size:.85rem}',
        '@media(max-width:560px){header{padding:max(3.75rem,60px) 0 2rem}'
        '.skip:focus{top:.5rem;display:inline-flex;align-items:center;min-height:44px;'
        'padding:.45rem .7rem;line-height:1.25;outline-offset:2px}'
        'h1{font-size:clamp(1.85rem,6vw,2.2rem)}.lead{font-size:1rem;margin:.65rem 0}.warning{margin:.7rem 0}.archive-age{margin:.7rem 0 0}article,.card{padding:1rem}',
        'th,td{padding:.55rem .65rem}.metadata{display:block}.metadata span{display:block;margin:.3rem 0}}',
        '@media(prefers-reduced-motion:reduce){*,*::before,*::after{scroll-behavior:auto!important}}',
        '#atlas-filters[hidden],#atlas-empty[hidden],#compare-empty[hidden],',
        '.cards>.card[hidden],#compare-table tbody tr[hidden]{display:none!important}',
        '#atlas-filters{display:flex;flex-wrap:wrap;align-items:end;gap:.8rem;',
        'padding:1rem;border:1px solid #41637a;background:#102238;',
        'border-radius:.75rem;margin:1rem 0}',
        '#atlas-filters label{display:grid;gap:.25rem;font-weight:650;min-width:0}',
        '#atlas-filters input,#atlas-filters select{font:inherit;background:#071827;',
        'color:#fff;border:1px solid #60809a;border-radius:.45rem;',
        'min-height:2.7rem;padding:.55rem;max-width:100%}',
        '#atlas-filters input{width:min(100%,18rem)}',
        '#atlas-filters select{width:100%;min-width:0}',
        '#atlas-filters .step-direction-hint{max-width:28ch;overflow-wrap:anywhere;font-weight:400}',
        '#atlas-filters button{font:inherit;background:#8be6e2;color:#062033;',
        'border:0;border-radius:.45rem;min-height:2.7rem;padding:.55rem .9rem;',
        'cursor:pointer;font-weight:700}',
        '#atlas-filters :is(input,select,button):focus-visible{outline:3px solid #ffca7f;outline-offset:2px}',
        '.atlas-jumps{display:flex;flex-wrap:wrap;gap:.5rem 1rem;margin:0 0 1rem}',
        '.atlas-jumps a{display:inline-flex;align-items:center;min-height:44px;font-weight:700;overflow-wrap:anywhere}',
        '.filter-link{display:inline-block;margin:.1rem 0 .9rem;font-weight:700}',
        '#atlas-filter-link[hidden]{display:none}',
        '#subject-coverage-csv{font:inherit;font-weight:700;background:#8be6e2;color:#062033;',
        'border:0;border-radius:.55rem;min-height:44px;padding:.6rem 1rem;cursor:pointer}',
        '#subject-coverage-csv:focus-visible{outline:3px solid #ffca7f;outline-offset:3px}',
        '#subject-coverage-csv[hidden]{display:none!important}',
        '#compare-csv,#compare-daily-csv,#pair-csv,#pair-change-csv,#pair-daily-csv,.detail-daily-csv{font:inherit;font-weight:700;background:#8be6e2;color:#062033;',
        'border:0;border-radius:.55rem;min-height:44px;padding:.6rem 1rem;cursor:pointer}',
        '#compare-csv:focus-visible,#compare-daily-csv:focus-visible,#pair-csv:focus-visible,#pair-change-csv:focus-visible,#pair-daily-csv:focus-visible,.detail-daily-csv:focus-visible{outline:3px solid #ffca7f;outline-offset:3px}',
        '#compare-csv:disabled,#compare-daily-csv:disabled{opacity:.5;cursor:not-allowed}',
        '#compare-week-changes-csv{font:inherit;font-weight:700;background:#8be6e2;color:#062033;border:0;border-radius:.55rem;min-height:44px;padding:.6rem 1rem;cursor:pointer}',
        '#compare-week-changes-csv:focus-visible{outline:3px solid #ffca7f;outline-offset:3px}',
        '#compare-week-changes-csv:disabled{opacity:.5;cursor:not-allowed}',
        '#compare-week-changes-csv[hidden]{display:none!important}',
        '#compare-csv[hidden],#compare-daily-csv[hidden],#pair-csv[hidden],#pair-change-csv[hidden],#pair-daily-csv[hidden],.detail-daily-csv[hidden]{display:none!important}',
        '#pair-form{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,15rem),1fr));gap:.8rem;margin:1rem 0}',
        '#pair-form[hidden],#pair-output[hidden],#pair-changes[hidden],#pair-share[hidden]{display:none!important}',
        '#pair-form label{display:grid;gap:.3rem;font-weight:650;min-width:0}',
        '#pair-form select{width:100%;min-width:0;max-width:100%;padding:.75rem;background:#182b44;color:#fff;border:1px solid #7b93ab;border-radius:.5rem}',
        '#pair-form select:focus-visible{outline:3px solid #ffca7f;outline-offset:2px}',
        '#pair-form button{min-height:44px;padding:.65rem 1rem;cursor:pointer;background:#234763;color:#fff;border:1px solid #8aa7c0;border-radius:.5rem;font-weight:650}',
        '#pair-form button:focus-visible{outline:3px solid #ffca7f;outline-offset:2px}',
        '#pair-daily-charts[hidden]{display:none!important}',
        '.pair-chart-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem;margin:1rem 0}',
        '.pair-daily-chart{margin:0;min-width:0;padding:1rem;background:#12253b;border:1px solid #41637a;border-radius:.7rem}',
        '.pair-daily-chart figcaption{font-weight:750;overflow-wrap:anywhere;margin-bottom:.6rem}',
        '.pair-daily-chart svg{display:block;width:100%;height:auto;max-height:10rem}',
        '.pair-zero-axis{stroke:#8eabc0;stroke-width:1.6}',
        '.pair-daily-line{fill:none;stroke:#8be6e2;stroke-width:2.8;stroke-linecap:round;stroke-linejoin:round}',
        '.pair-daily-chart p{font-size:.8rem;margin:.35rem 0 0}',
        '@media(max-width:560px){.pair-chart-grid{grid-template-columns:minmax(0,1fr)}}',
        '.filter-warning{padding:.8rem 1rem;border:2px solid #ffca7f;background:#352b26;color:#fff3dc}',
        '@media(max-width:560px){#atlas-filters{display:grid}#atlas-filters input{width:100%}}',
        '@media print{@page{size:auto;margin:14mm}',
        ':root{color-scheme:light!important;background:#fff!important;color:#101820!important;font-size:10pt}',
        'body,header,main,.wrap,article,.card,.spotlight,.subject-example,.warning,.archive-age,.metadata,.muted,.lead,.eyebrow,footer,.badge,.signal-item,.signal-label,.signal-counts,.signal-step-counts,.pair-daily-chart,.filter-warning,.spotlight-number,.spotlight-context,caption{background:#fff!important;color:#101820!important;box-shadow:none!important;text-shadow:none!important}',
        '.wrap{width:100%!important;max-width:none!important}',
        'header{padding:0 0 .8rem!important;border-bottom:2px solid #444!important}',
        'main{padding:0!important}',
        'h1{font-size:22pt!important}h2{font-size:15pt!important}',
        'h2,h3,h4,summary,thead{break-after:avoid}',
        'details::details-content{content-visibility:visible!important}',
        '.cards>.card[hidden]{display:block!important}',
        '#compare-table tbody tr[hidden]{display:table-row!important}',
        '.print-cohort-note{display:block!important;font-weight:750;border-left:3px solid #333;padding:.35rem .6rem}',
        '#atlas-results,#compare-results,#atlas-empty,#compare-empty,#atlas-filter-warning{display:none!important}',
        '.card,article,.spotlight,.subject-example,figure,.signal-item,tr{break-inside:avoid}',
        '.cards,.spotlight-grid,.subject-examples,.pair-chart-grid{display:block!important}',
        '.card,article,.spotlight,.subject-example{margin:.4rem 0!important;padding:.55rem!important;border:1px solid #666!important}',
        'a{color:#124b75!important;text-decoration:underline!important}',
        '.hero-action,.save-action,.save-note,.print-note,.skip,#atlas-filters,.filter-link,button,.subject-scroll-note,.share-restore,#pair-form{display:none!important}',
        '.scroll{overflow:visible!important;width:100%!important;max-width:100%!important}',
        'table{table-layout:fixed!important;width:100%!important;min-width:0!important;font-size:7.5pt!important}',
        'th,td{position:static!important;white-space:normal!important;overflow-wrap:anywhere!important;padding:.25rem!important;background:#fff!important;color:#101820!important}',
        'svg{max-width:100%!important}',
        '.signal-track{border:1px solid #555!important;background:#fff!important}',
        '.signal-segment{print-color-adjust:exact}',
        '.warning,.archive-age{border-left:3px solid #222!important}',
        '}',
        '</style></head><body>',
        '<a class="skip" href="#main">Skip to atlas</a>',
        '<header><div class="wrap"><div class="eyebrow">Dayflare / EN + RU Wikipedia</div>',
        '<h1>Where did attention change?</h1>',
        '<a class="hero-action" href="#overview">Explore ' + str(len(rows)) +
        ' measured histories ↓</a>',
        '<div class="metadata"><span><strong>Observed:</strong> ' + escape(observed) + ' UTC</span>',
        '<span><strong>Retrieved:</strong> ' + escape(candidate["retrieved_at"]) + '</span>',
        '<span><strong>Series:</strong> ' + str(len(rows)) + ' selected titles</span></div>',
        '<div class="warning" role="note"><strong>' + escape(status) + '</strong>. ',
        ('This dated snapshot is <strong>not</strong> a live feed, ' if historical_edition
         else 'This is an offline preview, <strong>not</strong> a public release, live feed, '),
        'stable historical page-ID series or representative ranking.</div>',
        '<p class="archive-age"><strong>Archive age:</strong> Last observed <time datetime="' +
        escape(end, quote=True) + '">' + escape(end) + ' UTC</time>. ',
        '<span id="atlas-observation-age" data-observed-end="' + escape(end, quote=True) +
        '">Historical archive; age cannot be calculated without JavaScript. Not live.</span></p>',
        '<p class="lead">Explore selected title histories as measured daily request counts. ',
        'Inspect five full weeks, exact values and original source endpoints—without opaque scores.</p>',
        '<p class="save-action"><a class="save-snapshot" href="" download="dayflare-m1-' +
        escape(end, quote=True) + '-' + escape(proof["candidate_sha256"][:12], quote=True) +
        '.html">Save this dated HTML offline ↓</a></p>',
        '<p class="save-note">Keep this self-contained observation even after a hosted refresh. '
        'Works without JavaScript; if your browser does not download it, use Save Page As (HTML only). '
        'An offline copy is not a public immutable Share URL.</p>',
        '<p class="print-note">For a paper or PDF evidence copy, use browser Print / Save as PDF. ',
        'Modern browsers include collapsed history and source evidence automatically; ',
        'in older browsers, expand the desired sections first. ',
        'Dated source notes and visible exact tables remain included; not live.</p></div></header>',
        '<main id="main" class="wrap">',
        '<section class="share-restore" id="share-restore" tabindex="-1" role="status" aria-live="polite"',
        ' data-dataset="' + escape(proof["candidate_sha256"], quote=True) +
        '" data-method="' + escape(candidate["method_version"], quote=True) +
        '" data-end="' + escape(end, quote=True) + '">',
        '<p id="share-message">This dataset-bound share requires JavaScript to restore the exact history. ',
        'You can still browse all available dated evidence below.</p>',
        '<p><a href="#overview">Browse current snapshot</a></p></section>',

        '<section class="spotlights" aria-labelledby="spotlight-heading">',
        '<h2 id="spotlight-heading">Start with a measured change</h2>',
        '<p class="muted">Largest positive and negative absolute weekly changes ',
        'within these selected titles only. The comparison is last complete ',
        'week minus the preceding four-week median; neither a Wikipedia-wide ',
        'ranking nor a validated rising/fading classification.</p>',
        '<div class="spotlight-grid">',
        *_spotlights(rows, end),
        '</div></section>',
        '<section aria-labelledby="subject-examples-heading">',
        '<h2 id="subject-examples-heading">Choose a subject example</h2>',
        '<p class="muted">Each shortcut opens one exact title history from the selected ',
        'subject cohort: the largest absolute weekly change within that subject. ',
        'Ties follow the original selection order. These are examples, not ',
        'subject-wide rankings, filters, or validated trends.</p>',
        '<nav class="subject-examples" aria-label="Measured subject examples">',
        _subject_examples(rows, by_id),
        '</nav><h3 id="subject-coverage-heading">How the selected subjects changed</h3>',
        '<p class="muted">Counts are the number of selected title histories with an exact ',
        'increase, decrease or no change against their own four-week median. ',
        'Each title is counted once, irrespective of active discovery filters; ',
        'these are not validated rising/fading labels, population comparisons or ',
        'Wikipedia-wide topic trends. Choose a subject to filter all its selected ',
        'titles with JavaScript, or inspect one measured example without it.</p>',
        _subject_change_coverage(rows, by_id, end),
        '<p><button type="button" id="subject-coverage-csv" hidden>Download selected-subject coverage CSV</button> ',
        '<span class="muted">All selected titles, independent of active filters; not Wikipedia-wide.</span></p>',
        '<p id="subject-coverage-csv-status" role="status" aria-live="polite"></p>',
        '</section>',
        '<h2 id="overview">Discover a measured change</h2>',
        '<p class="muted">Browse selected English and Russian titles, or filter by ',
        'edition, subject and exact weekly change.</p>',
        '<details id="atlas-method" class="method-explainer">',
        '<summary>How the weekly change is measured</summary>',
        '<p>Cards compare the last complete seven days with the median of the ',
        'four preceding complete seven-day totals. A larger share is not proof of a cause. ',
        'Choose a title to inspect its 35 exact daily observations and evidence.</p>',
        '<p>Order by exact last-week change in requests (last week minus the ',
        'four-week median), not by importance or Wikipedia-wide popularity. ',
        'Last-week volume orders by the most recent complete seven-day request total, ',
        'not by change or a Wikipedia-wide popularity ranking. ',
        'Week-to-week gain/drop orders by the signed exact difference between '
        'the last and immediately prior complete UTC week; these are absolute '
        'request counts, not percentages or changes against the median. '
        'Largest daily rise orders by the biggest positive difference between ',
        'two consecutive UTC days in these 35 observations (34 comparisons; ',
        'first day has no predecessor). Zero means no positive step, not a missing day. ',
        'Relative ordering divides that exact signed difference by the ',
        'four-week median, without rounding. Zero baselines are unavailable ',
        'and sort last in both directions; tiny baselines can magnify ',
        'percentages. No thresholds or lifecycle classes are inferred. ',
        'The original editorial selection is preserved without JavaScript.</p>',
        '<p>Filter by the exact signed difference: positive, negative or ',
        'zero. This is a measured comparison, <strong>not</strong> a validated ',
        'rising, returning or fading classification. ',
        'The separate week-to-week direction filter uses the sign of last complete ',
        'UTC week minus immediately preceding complete UTC week; the filters ',
        'can be combined without redefining either metric. ',
        'The card’s separate latest-week step subtracts the immediately preceding ',
        'complete UTC week from the last complete UTC week. It is not the four-week ',
        'median delta and does not establish a trend or cause.</p>',
        '</details>',
        '<form id="atlas-filters" aria-label="Filter selected titles" hidden>',
        '<label for="atlas-query">Find a title (е matches ё; _ matches spaces) or current page ID (id:5134)<input id="atlas-query" type="search" ',
        'autocomplete="off" maxlength="120" placeholder="Search English or Russian titles"></label>',
        '<label for="atlas-edition">Edition<select id="atlas-edition">',
        '<option value="all">Both editions</option>',
        '<option value="en.wikipedia">English</option>',
        '<option value="ru.wikipedia">Russian</option></select></label>',
        '<label for="atlas-subject">Subject<select id="atlas-subject">',
        '<option value="all">All subjects</option>',
        "".join('<option value="' + escape(subject, quote=True) + '">' +
                escape(subject.replace("/", " / ").title()) + '</option>'
                for subject in sorted(set(by_id.values()))),
        '</select></label>',
        '<label for="atlas-order">Sort selected titles<select id="atlas-order">',
        '<option value="editorial">Original</option>',
        '<option value="volume">Last-week volume</option>',
        '<option value="daily-rise">Largest daily rise</option>',
        '<option value="increase">Increase</option>',
        '<option value="decrease">Decrease</option>',
        '<option value="step-rise">Week-to-week gain</option>',
        '<option value="step-fall">Week-to-week drop</option>',
        '<option value="relative-increase">Relative rise (%)</option>',
        '<option value="relative-decrease">Relative fall (%)</option>',
        '</select></label>',
        '<label for="atlas-change">Exact weekly change (vs four-week median)<select id="atlas-change">',
        '<option value="all">All changes</option>',
        '<option value="positive">Increase</option>',
        '<option value="negative">Decrease</option>',
        '<option value="unchanged">No change</option>',
        '</select></label>',
        '<label for="atlas-step-direction">Latest vs prior UTC week<select id="atlas-step-direction">',
        '<option value="all">All directions</option>',
        '<option value="positive">Gain</option>',
        '<option value="negative">Drop</option>',
        '<option value="unchanged">No change</option>',
        '<option value="opposite">Opposite signs</option>',
        '</select><small class="step-direction-hint">Opposite signs: the week-to-week change and the four-week median change have different nonzero signs.</small></label><button type="reset">Show all</button></form>',
        '<p id="atlas-filter-warning" class="filter-warning" role="alert" hidden></p>',
        '<a id="atlas-filter-link" class="filter-link" href="#overview" hidden>Open a link to these filters ↗</a>',
        '<p id="atlas-results" role="status" aria-live="polite">All ' +
        str(len(rows)) + ' selected titles shown.</p>',
        '<p id="atlas-empty" hidden>No matching titles in this selected archive. ',
        'Use Show all to restore every history.</p>',
        '<p class="print-cohort-note">Complete selected atlas: all ' + str(len(rows)) +
        ' selected title histories and exact weekly comparisons are included in this printout, '
        'regardless of on-screen discovery filters. Observation dates and methods are unchanged.</p>',
        '<nav class="atlas-jumps" aria-label="Atlas sections">',
        '<a href="#compare">Compare weekly counts ↓</a>',
        '<a href="#evidence">Inspect all daily histories ↓</a></nav>',
        '<div class="cards">'
    ]
    entries = []
    for row in rows:
        weeks, baseline, delta = _weekly(row)
        subject = by_id[(row["project"], row["page_id"])]
        title = escape(row["title"])
        edition = "EN" if row["project"] == "en.wikipedia" else "RU"
        ident = _uid(row)
        share_query = urlencode({
            "df_dataset": proof["candidate_sha256"],
            "df_method": candidate["method_version"],
            "df_end": end,
            "df_edition": row["project"],
            "df_page": str(row["page_id"]),
        })
        rise, rise_day = _daily_rise(row["daily"])
        entries.append((row, weeks, baseline, delta, subject, edition, ident, share_query))
        base.extend([
            '<div class="card" data-series="' + ident + '" data-title="' + escape(row["title"], quote=True) +
            '" data-page-id="' + str(row["page_id"]) +
            '" data-edition="' + escape(row["project"], quote=True) +
            '" data-subject="' + escape(subject, quote=True) +
            '" data-delta2="' + str((delta * 2).numerator) +
            '" data-baseline2="' + str((baseline * 2).numerator) +
            '" data-last-week="' + str(weeks[-1]) +
            '" data-daily-rise="' + str(rise) +
            '" data-week-step="' + str(_latest_week_step(weeks)) +
            '"><div class="badge">' + edition + ' · ' + escape(subject) + '</div>',
            '<h3' + (' lang="ru"' if edition == "RU" else '') + '><a href="#' + ident + '">' + title + '</a></h3>',
            '<p class="number">' + _label(weeks[-1]) + ' <small>requests / week</small></p>',
            '<p class="stat">' + escape(_signed(delta)) + ' vs baseline · ' + escape(_lift(delta,baseline)) + '</p>',
            '<p class="latest-week-step"><strong>Latest vs prior full UTC week:</strong> ' +
            escape(_signed(Fraction(_latest_week_step(weeks)))) +
            ' requests <small>(separate from the four-week median)</small></p>',
            ('<p class="daily-rise">Largest daily rise in 34 adjacent UTC-day comparisons: ' +
             _signed(Fraction(rise)) + ' requests on <time datetime="' +
             rise_day + '">' + rise_day + '</time> UTC · <a href="#day-' + ident +
             '-' + rise_day + '">Inspect exact day ↓</a></p>' if rise_day else
             '<p class="daily-rise">No positive one-day increase in 34 adjacent UTC-day comparisons; first day has no predecessor.</p>'),
            _weekly_bars(weeks, end),
            '<p class="chart-note">Five complete UTC weeks; each label shows the '
            'week start date. Bars start at zero; each title has its own scale. '
            '<a href="#compare">Exact weekly values</a></p>',
            '<p class="muted"><small>Last week is ' + escape((date.fromisoformat(end) - timedelta(days=6)).isoformat()) + ' – ' + escape(end) + ' UTC</small></p>',
            '<p class="card-pair-action"><a href="#compare-' + ident + '" class="card-pair" aria-label="' +
            escape("Compare " + edition + " " + row["title"] + ": exact weekly row or interactive pair", quote=True) +
            '">Compare this title ↗</a></p>',
            '<p class="share-action"><a href="?' + escape(share_query, quote=True) +
            '#share-restore">Share this exact history</a></p>',
            '</div>'
        ])
    base.extend(['</div><h2 id="compare" tabindex="-1">Compare exact weekly counts</h2>',
                 '<p class="muted">All rows use equivalent all-access/user request filters ',
                 'and the same complete UTC dates. These are selected title queries—not ',
                 'matched subjects across editions or population measurements. ',
                 'With JavaScript this table follows discovery filters; exact daily ',
                 'evidence remains available below.</p>',
                 '<p id="compare-results">All '+
                 str(len(rows))+' selected title histories compared.</p>',
                 '<p><button type="button" id="compare-csv" hidden>Download visible weekly CSV</button> '
                 '<span class="muted">Dataset-bound CSV; counts are requests, not people.</span></p>',
                 '<p id="compare-csv-status" role="status" aria-live="polite"></p>',
                 '<p><button type="button" id="compare-week-changes-csv" hidden>Download visible weekly changes CSV</button> ',
                 '<span class="muted">Five source-checked UTC weeks per visible title; the first change has no predecessor.</span></p>',
                 '<p id="compare-week-changes-csv-status" role="status" aria-live="polite"></p>',
                 '<p><button type="button" id="compare-daily-csv" hidden>Download visible daily CSV</button> ',
                 '<span class="muted">35 exact UTC daily requests per visible title; no guessed zeros.</span></p>',
                 '<p id="compare-daily-csv-status" role="status" aria-live="polite"></p>',
                 '<p id="compare-empty" hidden>No matching histories in this weekly ',
                 'comparison. Use Show all above.</p>',
                 '<div class="scroll" tabindex="0" aria-label="Scrollable weekly comparison table">',
                 '<table id="compare-table"><caption>Five complete seven-day weeks (oldest first); exact request totals</caption><thead><tr>',
                 '<th scope="col">Title / edition</th>'])
    for n in range(5):
        week_start = first + timedelta(days=7*n)
        week_end = week_start + timedelta(days=6)
        base.append('<th scope="col" data-week-start="' + week_start.isoformat() +
                    '" data-week-end="' + week_end.isoformat() + '">' +
                    week_start.strftime('%b %d') + '–' + week_end.strftime('%b %d') + '</th>')
    base.extend(['<th scope="col">Δ vs median</th></tr></thead><tbody>'])
    for row, weeks, baseline, delta, subject, edition, ident, share_query in entries:
        base.append('<tr id="compare-'+ident+'" data-series="'+ident+'" tabindex="-1"><th scope="row"><a' + (' lang="ru"' if edition == "RU" else '') + ' href="#'+ ident +'">' + escape(row["title"]) + '</a> ('+edition+')</th>')
        base.extend('<td>'+_label(total)+'</td>' for total in weeks)
        base.append('<td>'+escape(_signed(delta))+'</td></tr>')
    pair_options = ''.join(
        '<option value="' + ident + '"' + (' lang="ru"' if edition == "RU" else '') + '>' + edition + ' · ' + escape(row["title"]) + '</option>'
        for row, weeks, baseline, delta, subject, edition, ident, share_query in entries
    )
    base.extend([
        '</tbody></table></div>',
        '<section id="pair-compare" aria-labelledby="pair-heading">',
        '<h2 id="pair-heading">Compare two selected titles</h2>',
        '<p class="muted">Pick any two editorially selected title histories to see '
        'their exact weekly requests side by side. The source windows and filters '
        'are the same; the titles need not identify equivalent topics. '
        'No cause or lifecycle classification is inferred.</p>',
        '<form id="pair-form" aria-label="Choose two histories to compare" hidden>',
        '<label for="pair-left">First title<select id="pair-left">',
        '<option value="">Choose a title</option>' + pair_options + '</select></label>',
        '<label for="pair-right">Second title<select id="pair-right">',
        '<option value="">Choose a different title</option>' + pair_options + '</select></label>',
        '<button type="reset">Clear pair</button></form>',
        '<p id="pair-status" role="status" aria-live="polite">Without JavaScript, '
        'compare every selected title using the full weekly table above.</p>',
        '<p><a id="pair-share" href="#pair-compare" hidden>Share this exact pair ↗</a></p>',
        '<p><button type="button" id="pair-csv" hidden>Download selected pair CSV</button> ',
        '<span class="muted">Exactly two selected titles; same UTC weeks, not an identity match.</span></p>',
        '<p id="pair-csv-status" role="status" aria-live="polite"></p>',
        '<p><button type="button" id="pair-daily-csv" hidden>Download selected pair daily CSV</button> ',
        '<span class="muted">35 exact UTC days per title; one source-derived count per date.</span></p>',
        '<p id="pair-daily-csv-status" role="status" aria-live="polite"></p>',
        '<p class="muted">Weekly table: scroll sideways or focus it and use arrow keys ',
        'to inspect all five UTC weeks and the exact signed difference.</p>',
        '<div class="scroll" id="pair-output" tabindex="0" hidden '
        'aria-label="Two selected title histories, exact weekly comparison">',
        '<table id="pair-table"><caption>Two title-scoped request histories: '
        'five aligned complete UTC weeks, oldest first; exact counts</caption>',
        '<thead></thead><tbody></tbody></table></div>',
        '<p class="muted">Week-over-week Δ is each title\'s exact UTC weekly total '
        'minus its own preceding week. The first week has no predecessor (—); '
        'signed changes are requests, not percentages or comparisons of populations.</p>',
        '<div class="scroll" id="pair-changes" tabindex="0" hidden '
        'aria-label="Scrollable exact week-over-week changes for two titles">',
        '<table id="pair-changes-table"><caption>Five complete UTC weeks: '
        'signed request changes since the prior week for each selected title</caption>',
        '<thead><tr><th scope="col">UTC week</th>'
        '<th scope="col">First title Δ</th>'
        '<th scope="col">Second title Δ</th></tr></thead><tbody></tbody></table></div>',
        '<p><button type="button" id="pair-change-csv" hidden>Download pair weekly changes CSV</button> ',
        '<span class="muted">One row per title and UTC week; the first change is unavailable, not zero.</span></p>',
        '<p id="pair-change-csv-status" role="status" aria-live="polite"></p>',
        '<div id="pair-daily-charts" aria-label="Aligned daily request charts" hidden></div></section>',
        '<h2 id="evidence" tabindex="-1">Inspect exact daily history &amp; evidence</h2>'
    ])
    for row, weeks, baseline, delta, subject, edition, ident, share_query in entries:
        base.extend(['<article id="'+ident+'" aria-labelledby="heading-'+ident+'">',
                     '<div class="badge">'+edition+' · '+escape(subject)+'</div>',
                     '<h3 id="heading-'+ident+'"' + (' lang="ru"' if edition == "RU" else '') + '>'+escape(row["title"])+'</h3>',
                     '<p class="muted">Selected Wikipedia page ID '+str(row["page_id"])+
                     '; title-scoped measurements do not verify historical ID continuity.</p>',
                     '<p class="current-context"><a href="' +
                     escape(_article_href(row["project"], row["title"]), quote=True) +
                     '" rel="noopener noreferrer">Open observed title on Wikipedia ↗</a> ' +
                     '<span class="muted">(the address may redirect or no longer exist; ' +
                     'this is not a verified historical page-ID link)</span></p>',
                     '<p class="page-id-context"><a href="' +
                     escape(_page_id_href(row["project"], row["page_id"]), quote=True) +
                     '" rel="noopener noreferrer">Open current page by selected ID ↗</a> ' +
                     '<span class="muted">This ID-based URL follows the present page if available; ' +
                     'it cannot verify the identity behind 35 days of title-scoped requests.</span></p>',
                     '<p class="detail-share"><a href="?' + escape(share_query, quote=True) +
                     '#share-restore">Share this exact history ↗</a> ' +
                     '<span class="muted">Same dataset, method and observation end; ' +
                     'the link will not substitute another title history.</span></p>',
                     '<p class="detail-pair-action"><a href="#compare-'+ident+'" class="detail-pair">Compare this title ↗</a> ' +
                     '<span class="muted">With JavaScript, choose a second selected history; ' +
                     'without it, inspect this exact row in the five-week table.</span></p>',
                     '<div class="metrics"><p><strong>Last week</strong><br>'+_label(weeks[-1])+'</p>',
                     '<p><strong>Four-week median</strong><br>'+_label(baseline)+'</p>',
                     '<p><strong>Absolute Δ</strong><br>'+escape(_signed(delta))+'</p>',
                     '<p><strong>Relative Δ</strong><br>'+escape(_lift(delta,baseline))+'</p></div>',
                     _detail_weekly_totals(weeks, end),
                     _daily_curve(row["daily"], ident),
                     '<p class="detail-download"><button type="button" class="detail-daily-csv" data-series="' + ident +
                     '" hidden>Download this title’s 35-day CSV</button> ' +
                     '<span class="detail-daily-csv-status" role="status" aria-live="polite"></span></p>',
                     '<div class="scroll" tabindex="0" aria-label="Scrollable exact daily history for '+escape(row["title"],quote=True)+'">',
                     '<table><caption>Daily all-access/user requests · '+escape(observed)+' UTC</caption>',
                     '<thead><tr><th scope="col">UTC date</th><th scope="col">Requests</th></tr></thead><tbody>'])
        for point in row["daily"]:
            base.append('<tr id="day-'+ident+'-'+escape(point["date"], quote=True)+'"><th scope="row">'+escape(point["date"])+'</th><td>'+_label(point["views"] )+'</td></tr>')
        source=row["source"]
        base.extend(['</tbody></table></div><details><summary>View source endpoint and retained-body SHA-256</summary>',
                     '<p><strong>Source:</strong> <a class="source" href="'+escape(source["endpoint"],quote=True)+'" rel="noopener noreferrer">'+escape(source["endpoint"])+'</a></p>',
                     '<p><strong>Requested:</strong> '+escape(source["requested_at"])+
                     ' · HTTP '+str(source["http_status"])+'</p>',
                     '<p><strong>Decoded response SHA-256:</strong><br><code class="source">'+escape(source["body_sha256"])+'</code></p>',
                     '<p class="muted">Receipt agreement is not independent verification of Wikimedia origin, source licensing or page moves.</p>',
                     '</details><p><a href="#overview">↑ Back to discovery</a> · <a href="#compare">Weekly comparison</a></p></article>'])
    base.extend(['</main><footer><div class="wrap"><strong>What these counts mean:</strong> ',
                 'Requests are not unique people, approval, importance or causation. ',
                 'A selected title absent from another source is not zero interest. ',
                 'A provider-reported zero appears only as an observed response value; ',
                 'missing days reject the entire candidate. English and Russian are ',
                 ('Wikipedia editions, not countries. A dated snapshot is not a live feed.'
                  if historical_edition else
                  'Wikipedia editions, not countries. A rolling preview is not a live publication.'),
                 '<p><small>Dataset '+escape(candidate["dataset_id"])+
                 ' · method '+escape(candidate["method_version"])+
                 ' · canonical candidate SHA-256 '+escape(proof["candidate_sha256"])+'</small></p>',
                 # Keep the canonical historical renderer byte-compatible by default.
                 ('<p><a id="source-feedback" href="https://github.com/drevendev/Dayflare">Source and feedback on GitHub</a></p>'
                  if source_feedback else ''),
                 '</div></footer><script>',
                 _FILTER_SCRIPT,
                 '</script><script>',
                 Path(__file__).with_name("m1_dataset_share.js").read_text(encoding="utf-8"),
                 '</script><script>',
                  _AGE_SCRIPT,
                  '</script></body></html>\n'])
    return "".join(base).encode("utf-8")


def export_verified_preview(bundle: Path, destination: Path, *, now=None,
                            historical_edition: bool = False,
                            source_feedback: bool = False) -> dict:
    """Never overwrite output or export unverified/tampered candidate bytes."""
    from .rolling_pageview_source import (SourceError, _atomic_new_dir, _bytes, sha,
                                          strict_json, verify_bundle, MAX_BYTES, MAX_SEED_BYTES)
    bundle, destination = Path(bundle), Path(destination)
    proof = verify_bundle(bundle, now=now)
    candidate_raw = _bytes(bundle / "candidate.json", MAX_BYTES)
    seed_raw = _bytes(bundle / "seeds.json", MAX_SEED_BYTES)
    if sha(candidate_raw) != proof["candidate_sha256"] or sha(seed_raw) != proof["seed_sha256"]:
        raise SourceError("source input changed after verification; no preview")
    doc = strict_json(candidate_raw, "candidate", max_bytes=MAX_BYTES)
    seed = strict_json(seed_raw, "seed", max_bytes=MAX_SEED_BYTES)
    html = render_html(doc, seed, proof, historical_edition=historical_edition,
                       source_feedback=source_feedback)
    if destination.exists() or destination.is_symlink():
        raise SourceError("preview destination already exists; cannot replace previous evidence")
    if destination.parent.is_symlink() or not destination.parent.is_dir():
        raise SourceError("preview parent must be existing real directory")
    # Invariant rechecked before publish; this still does not authenticate origin.
    repeated = verify_bundle(bundle, now=now)
    if repeated != proof:
        raise SourceError("source verification changed during preview build")
    manifest = {
        "schema_version": "dayflare.local-rolling-preview.v1",
        "candidate_sha256": proof["candidate_sha256"],
        "source_seed_sha256": proof["seed_sha256"],
        "html_sha256": sha256(html).hexdigest(),
        "dataset_id": doc["dataset_id"],
        "observation_end": doc["observation_end"],
        "retrieved_at": doc["retrieved_at"],
        "series": len(doc["series"]),
        "provenance_status": proof["provenance_status"],
        "publication_status": ("HOSTED_EDITION_CANDIDATE_NOT_PUBLISHED" if historical_edition
                               else "LOCAL_PREVIEW_NOT_PUBLISHED"),
    }
    from .rolling_window_gate import canonical
    with tempfile.TemporaryDirectory(prefix=".dayflare-preview-", dir=destination.parent) as name:
        tmp = Path(name)
        (tmp / "index.html").write_bytes(html)
        (tmp / "preview-manifest.json").write_bytes(canonical(manifest))
        if sha256((tmp / "index.html").read_bytes()).hexdigest() != manifest["html_sha256"]:
            raise SourceError("preview HTML readback mismatch")
        _atomic_new_dir(tmp, destination)
    return manifest



def export_staged_current_preview(stage_root: Path, destination: Path, *,
                                  source_feedback: bool = False) -> dict:
    """Export the accepted LOCAL v2 source version, never an unchecked candidate.

    Hold the same advisory lock as stage() across verification and the atomic
    no-replace preview export. Another cooperative refresh cannot advance the
    current pointer between selection and publication of this local HTML.
    """
    from .rolling_window_gate import stamp
    from .stage_rolling_version import (
        StageError, SOURCE_SCHEMA, _check_directory, _current, _exclusive,
        _version_files,
    )

    stage_root = Path(stage_root)
    _check_directory(stage_root)
    _check_directory(stage_root / "versions")  # Reject an intermediate symlink.
    with _exclusive(stage_root):
        pointer = _current(stage_root)
        if pointer is None:
            raise StageError("no current staged version to preview")
        digest = pointer["version_sha256"]
        version = _version_files(stage_root, digest)
        if version["schema_version"] != SOURCE_SCHEMA:
            raise StageError("current version is candidate-only v1; retained source required")
        # The historical retrieval instant, not today's date, defines the
        # completeness gate for byte-for-byte archived source replay.
        return export_verified_preview(
            stage_root / "versions" / digest / "source",
            destination,
            now=stamp(pointer["retrieved_at"]),
            source_feedback=source_feedback,
        )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-stage", action="store_true",
                        help="export the verified current immutable v2 stage, not a source bundle")
    parser.add_argument("--source-feedback", action="store_true",
                        help="include repository feedback link in a new preview; omit for pinned replay")
    parser.add_argument("source_bundle", type=Path,
                        help="retained source bundle, or stage root with --from-stage")
    parser.add_argument("local_preview_directory", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.from_stage:
            result = export_staged_current_preview(args.source_bundle, args.local_preview_directory,
                                                   source_feedback=args.source_feedback)
        else:
            result = export_verified_preview(args.source_bundle, args.local_preview_directory,
                                             source_feedback=args.source_feedback)
    except (OSError, ValueError) as exc:
        print(f"PREVIEW_REJECTED: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
