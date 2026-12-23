"""Regenerate the homepage's two accepted M1 examples from a pinned release.

This intentionally reads an independently accepted offline release directory, not
Wikipedia, the default branch or an unreviewed future candidate. The immutable
commit URL remains useful without a Pages deployment or JavaScript.
"""
from __future__ import annotations

import argparse
from html import escape, unescape
from decimal import Decimal
from datetime import date, timedelta
import os
from pathlib import Path
import re
import stat
import tempfile

from tools.m1_readme_sync import (
    SyncError, _read_regular, accepted_manifest, digest, render as render_readme,
)
from tools.m1_home_window_sync import _reject_linked_output_path, _revisions

START = "<!-- dayflare:m1-home:start -->"
END = "<!-- dayflare:m1-home:end -->"
RAW = "https://raw.githubusercontent.com/drevendev/Dayflare/{revision}/m1/index.html"
REVISION = re.compile(r"[0-9a-f]{40}\Z")
PRIMARY = re.compile(r'(<a class="primary" id="latest-atlas" href=")(?P<url>[^"]+)(">)')
PRIMARY_URL = re.compile(
    r'https://raw\.githubusercontent\.com/drevendev/Dayflare/'
    r'(?:gh-pages|[0-9a-f]{40})/m1/index\.html\Z'
)


def pin_primary_entry(html: str, pages_revision: str) -> str:
    """Bind the main discovery CTA to the same independently accepted revision
    as the generated spotlights; never direct a dated visit to mutable HEAD.
    """
    if not REVISION.fullmatch(pages_revision):
        raise SyncError("primary atlas revision must be a full accepted commit SHA")
    matches = list(PRIMARY.finditer(html))
    if html.count('id="latest-atlas"') != 1 or len(matches) != 1:
        raise SyncError("missing or ambiguous primary atlas entrypoint")
    match = matches[0]
    if PRIMARY_URL.fullmatch(match["url"]) is None:
        raise SyncError("unrecognized primary atlas URL; refuse silent substitution")
    new_url = RAW.format(revision=pages_revision)
    return html[:match.start("url")] + new_url + html[match.end("url"):]


SPOTLIGHT = re.compile(
    r'<a class="spotlight" href="#(?P<id>detail-(?:en|ru)-wikipedia-[0-9]+)">'
    r'<span class="badge">(?P<badge>[^<]+)</span>'
    r'<strong(?P<lang> lang="ru")?>(?P<title>[^<]+)</strong>'
    r'<span class="spotlight-number">(?P<change>[^<]+)</span>'
    r'<span class="spotlight-context">(?P<context>[^<]+)</span>'
    r'<span>Inspect 35 exact UTC days ↗</span></a>'
)


SPOTLIGHT_EMPTY = re.compile(
    r'<div class="spotlight spotlight-empty"><span class="badge">'
    r'(?P<badge>Largest (?:increase|decrease))</span><p>'
    r'(?P<empty>No (?:positive|negative) weekly change among these selected title histories\.)'
    r'</p></div>'
)


def source_examples(accepted_html: str, end: str) -> list[dict[str, str]]:
    """Only the generator's source-bound spotlight slots, not arbitrary HTML."""
    start = accepted_html.find('<section class="spotlights"')
    stop = accepted_html.find("</section>", start)
    if start < 0 or stop < start or accepted_html.count('<section class="spotlights"') != 1:
        raise SyncError("accepted atlas has no unique spotlight section")
    section = accepted_html[start:stop + len("</section>")]
    slots = sorted((m.start(), m.groupdict()) for pattern in (SPOTLIGHT, SPOTLIGHT_EMPTY)
                   for m in pattern.finditer(section))
    found = [item for _, item in slots]
    ids = [item["id"] for item in found if "id" in item]
    if (len(found) != 2 or len(set(ids)) != len(ids) or
            section.count('<a class="spotlight"') +
            section.count('<div class="spotlight spotlight-empty"') != 2):
        raise SyncError("accepted atlas does not have exactly two unique evidence slots")
    for index, item in enumerate(found):
        expected_badge = "Largest increase" if index == 0 else "Largest decrease"
        if "empty" in item:
            expected_empty = ("No positive" if index == 0 else "No negative")
            expected_empty += " weekly change among these selected title histories."
            if item["badge"] != expected_badge or item["empty"] != expected_empty:
                raise SyncError("accepted empty spotlight role disagrees with its message")
            continue
        is_ru = item["id"].startswith("detail-ru-")
        expected_badge += " · RU" if is_ru else " · EN"
        if item["badge"] != expected_badge or (item["lang"] and not is_ru):
            raise SyncError("accepted spotlight role, edition or language marker changed")
        if section.count('href="#' + item["id"] + '"') != 1:
            raise SyncError("ambiguous accepted spotlight link")
        if accepted_html.count('id="' + item["id"] + '"') != 1:
            raise SyncError("accepted spotlight detail target is missing or ambiguous")
        context = WEEK_CONTEXT.fullmatch(unescape(item["context"]))
        if context is None:
            raise SyncError("accepted spotlight weekly evidence cannot be parsed")
        expected_end = date.fromisoformat(end)
        expected_start = expected_end - timedelta(days=6)
        if (context["week_start"] != expected_start.isoformat() or
                context["week_end"] != expected_end.isoformat()):
            raise SyncError("accepted spotlight does not describe the complete source window")
        change = WEEK_CHANGE.fullmatch(unescape(item["change"]))
        if change is None:
            raise SyncError("accepted spotlight weekly evidence cannot be parsed")
        if (change["sign"] != ("+" if index == 0 else "−") or
                Decimal(change["change"].replace(",", "")) == 0):
            raise SyncError("accepted spotlight direction disagrees with its role")
    return found



# Render only values extracted from the independently pinned accepted HTML.
# A misleading spotlight mismatch must not silently become a chart.
WEEK_COUNT = r"(?:0|[1-9]\d{0,2}(?:,\d{3})*)"
WEEK_NUMBER = WEEK_COUNT + r"(?:\.5)?"
WEEK_CONTEXT = re.compile(
    r"Last complete UTC week (?P<week_start>\d{4}-\d{2}-\d{2})–"
    r"(?P<week_end>\d{4}-\d{2}-\d{2}): "
    rf"(?P<latest>{WEEK_COUNT}) requests; preceding four-week median "
    rf"(?P<baseline>{WEEK_NUMBER}) requests\.\Z"
)
WEEK_CHANGE = re.compile(
    rf"(?P<sign>[+−])(?P<change>{WEEK_NUMBER}) requests vs four-week median\Z"
)


def weekly_bars(item: dict[str, str]) -> str:
    """Exact, zero-origin baseline/final-week bars, independently scaled per title."""
    context = WEEK_CONTEXT.fullmatch(unescape(item["context"]))
    change = WEEK_CHANGE.fullmatch(unescape(item["change"]))
    if context is None or change is None:
        raise SyncError("accepted spotlight weekly evidence cannot be parsed")
    latest_text = context["latest"]
    baseline_text = context["baseline"]
    latest = Decimal(latest_text.replace(",", ""))
    baseline = Decimal(baseline_text.replace(",", ""))
    signed_change = Decimal(change["change"].replace(",", ""))
    if change["sign"] == "−":
        signed_change = -signed_change
    if latest - baseline != signed_change or max(latest, baseline) <= 0:
        raise SyncError("accepted spotlight change disagrees with exact weekly values")
    maximum = max(latest, baseline)
    rows = []
    for label, value, shown, current in (
        ("4-week median", baseline, baseline_text, False),
        ("Final week", latest, latest_text, True),
    ):
        width = f"{(value / maximum * 100):.1f}%"
        fill_class = "m1-home-bar-fill current" if current else "m1-home-bar-fill"
        rows.append(
            '      <div class="m1-home-bar-row">'
            '<span class="m1-home-bar-label">' + label + '</span>'
            '<span class="m1-home-bar-track" aria-hidden="true">'
            '<span class="' + fill_class + '" style="width:' + width + '"></span></span>'
            '<strong class="m1-home-bar-value">' + shown + '</strong></div>\n'
        )
    return (
        '    <div class="m1-home-bars" role="group" '
        'aria-label="Zero-origin weekly requests for ' +
        escape(unescape(item["title"]), quote=True) +
        '; each topic uses its own scale">\n' +
        "".join(rows) + '    </div>\n'
    )


def render_feature(source: str, manifest: dict, pages_revision: str) -> str:
    if not REVISION.fullmatch(pages_revision):
        raise SyncError("accepted Pages revision must be an exact 40-char commit SHA")
    values = source_examples(source, manifest["observation_end"])
    url = escape(RAW.format(revision=pages_revision), quote=True)
    result = (
        '<div id="m1-home-evidence" class="m1-home-evidence" '
        'data-dataset-id="' + escape(manifest["dataset_id"], quote=True) + '" '
        'data-html-sha256="' + escape(manifest["html_sha256"], quote=True) + '" '
        'data-observation-end="' + escape(manifest["observation_end"], quote=True) + '">\n'
    )
    for item in values:
        if "empty" in item:
            result += (
                '  <article class="m1-home-example">\n'
                '    <span class="m1-home-kind">' + escape(item["badge"]) + '</span>\n'
                '    <h3>No matching change</h3>\n'
                '    <p>' + escape(item["empty"]) + '</p>\n'
                '  </article>\n'
            )
            continue
        title = unescape(item["title"])
        language = ' lang="ru"' if item["id"].startswith("detail-ru-") else ""
        result += (
            '  <article class="m1-home-example" data-topic="' +
            escape(item["id"], quote=True) + '">\n'
            '    <span class="m1-home-kind">' + escape(unescape(item["badge"])) + '</span>\n'
            '    <h3' + language + '>' + escape(title) + '</h3>\n'
            '    <strong class="m1-home-change">' + escape(unescape(item["change"])) + '</strong>\n'
            '    <p>' + escape(unescape(item["context"])) + '</p>\n' +
            weekly_bars(item) +
            '    <a class="m1-home-link" href="' + url + '" data-m1-detail="' +
            escape(item["id"], quote=True) +
            '">Download pinned M1 HTML to inspect this title ↗</a>\n'
            '  </article>\n'
        )
    return result + '</div>'


def synchronize(html: str, generated: str) -> str:
    if html.count(START) != 1 or html.count(END) != 1:
        raise SyncError("missing or duplicate homepage example markers")
    left = html.index(START) + len(START)
    right = html.index(END)
    if right <= left:
        raise SyncError("invalid homepage example marker order")
    return html[:left] + "\n" + generated + "\n" + html[right:]


def run(site: Path, readme: Path, release: Path, pin: str, revision: str, *,
        write: bool = False) -> bool:
    _reject_linked_output_path(site)
    if site.resolve() == readme.resolve() or site.resolve().is_relative_to(release.resolve()):
        raise SyncError("homepage output overlaps accepted release or README")
    manifest = accepted_manifest(release, pin)
    site_bytes = _read_regular(site, 1024 * 1024)
    readme_bytes = _read_regular(readme, 512 * 1024)
    html = site_bytes.decode("utf-8")
    readme_text = readme_bytes.decode("utf-8")
    if render_readme(manifest) not in readme_text:
        raise SyncError("README does not document this independently accepted release")
    _, end, retrieved = _revisions(html)
    if end.isoformat() != manifest["observation_end"] or (
        retrieved.strftime("%Y-%m-%dT%H:%M:%SZ") != manifest["retrieved_at"]
    ):
        raise SyncError("homepage dates must first match the accepted M1 release")
    source_bytes = _read_regular(release / "index.html", 4 * 1024 * 1024)
    # Verify the exact buffer used to derive the visible evidence, not just an earlier read.
    if digest(source_bytes) != manifest["html_sha256"]:
        raise SyncError("homepage source HTML differs from independently pinned manifest")
    rendered = render_feature(source_bytes.decode("utf-8"), manifest, revision)
    updated = pin_primary_entry(synchronize(html, rendered), revision)
    if updated == html:
        return False
    if not write:
        raise SyncError("homepage examples differ from pinned accepted release; use --write")
    if (_read_regular(site, 1024 * 1024) != site_bytes or
            _read_regular(readme, 512 * 1024) != readme_bytes or
            accepted_manifest(release, pin) != manifest):
        raise SyncError("inputs changed during homepage synchronization")
    _reject_linked_output_path(site)
    fd, tmp = tempfile.mkstemp(prefix=".dayflare-spotlight-", dir=site.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(updated.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(tmp, stat.S_IMODE(site.stat().st_mode))
        if _read_regular(site, 1024 * 1024) != site_bytes:
            raise SyncError("homepage changed before replacement")
        _reject_linked_output_path(site)
        os.replace(tmp, site)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--accepted-m1", required=True, type=Path)
    parser.add_argument("--expected-manifest-sha256", required=True)
    parser.add_argument("--accepted-pages-revision", required=True)
    parser.add_argument("--site-index", type=Path, default=Path("site/index.html"))
    parser.add_argument("--readme", type=Path, default=Path("README.md"))
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    try:
        changed = run(args.site_index, args.readme, args.accepted_m1,
                      args.expected_manifest_sha256, args.accepted_pages_revision,
                      write=args.write)
    except (OSError, ValueError, UnicodeError, SyncError) as exc:
        parser.exit(1, f"M1 homepage examples rejected: {exc}\n")
    print("M1_HOME_EXAMPLES_UPDATED" if changed else "M1_HOME_EXAMPLES_MATCH")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
