"""Prepare a separate hosted-reader candidate from the exact reviewed preview."""
import argparse
from hashlib import sha256
from pathlib import Path

PREVIEW_SHA = "ca48f8506d4d9b8236d966e0ad78541e3089dd7f8ce1971f4532d87e85d51a8a"
VISITOR_SHA = "accda2f37ebdae4e93209eaf264e7df4c2c84797f78030c4a0260475604cabfd"
COPY = (
    ("UNPUBLISHED candidate · runtime-reported source.",
     "Historical experiment · runtime-reported source."),
    ("Thresholds remain unfrozen.</p>",
     "Thresholds remain unfrozen.</p>"
     "<p>Calendar sensitivity: both full-week matches survive six of seven "
     "same-weekday omission variants, but neither survives Sunday omission. "
     "These overlapping six-day diagnostics are not independent trials or probabilities.</p>"),
    ("<h2>Evidence and limits</h2>",
     '<h2>Evidence and limits</h2><p>Source: <a href="https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/reference/page-views.html">'
     'Wikimedia Analytics</a> (all-access, user, daily). Method: quiet-historical-title-panel-v1; '
     'profile method: quiet-recovery-sensitivity-v1.</p>'
     '<p><a href="https://github.com/drevendev/Dayflare/issues/14#issuecomment-7449145432">'
     'Separate weekday sensitivity evidence</a> (same source window, no new observations).</p>'),
)


def prepare(raw):
    """Only the pinned preview is eligible; do not rewrite arbitrary HTML."""
    if len(raw) != 9757 or sha256(raw).hexdigest() != PREVIEW_SHA:
        raise ValueError("reviewed preview mismatch")
    html = raw.decode("utf-8")
    for old, new in COPY:
        if html.count(old) != 1:
            raise ValueError("unexpected copy marker")
        html = html.replace(old, new, 1)
    result = html.encode("utf-8")
    if sha256(result).hexdigest() != VISITOR_SHA:
        raise ValueError("visitor candidate mismatch")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("preview", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.preview.open("rb") as source:
        result = prepare(source.read(9758))
    with args.output.open("xb") as target:
        target.write(result)
    print(VISITOR_SHA)


if __name__ == "__main__":
    main()
