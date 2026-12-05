"""Fixed exploratory title-window acquisition; no lifecycle or identity claims."""
import argparse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import time

from . import m1_quiet_sensitivity as quiet
from . import rolling_pageview_source as transport

START = date(2024, 7, 22)
END = START + timedelta(days=34)
PANEL = (
    ("en-f1-season", "en.wikipedia", "2024 Formula One World Championship"),
    ("ru-f1", "ru.wikipedia", "Формула-1"),
    ("en-olympics", "en.wikipedia", "2024 Summer Olympics"),
    ("en-angband", "en.wikipedia", "Angband (video game)"),
    ("ru-angband", "ru.wikipedia", "Angband"),
)
METHOD = "quiet-historical-title-panel-v1"
SCOPE = ("Purposive event-adjacent and contrast title queries, not a representative sample. "
         "No historical page-ID continuity or EN/RU equivalence established. "
         "Requests, not people; no causal explanation or frozen lifecycle labels.")


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def report(bodies):
    if set(bodies) != {key for key, _, _ in PANEL}:
        raise ValueError("incomplete or unexpected title panel")
    rows = []
    for key, project, title in PANEL:
        daily = transport.parse_pageviews(bodies[key], {"project": project, "title": title}, START, END)
        counts = [row["views"] for row in daily]
        rows.append({"id": key, "project": project, "title": title,
                     "weeks": [sum(counts[i:i+7]) for i in range(0, 35, 7)]})
    profiles = quiet.summarize(rows)
    return {"method": METHOD, "profile_method": quiet.VERSION, "scope": SCOPE,
            "observation_start": START.isoformat(), "observation_end": END.isoformat(),
            "daily_observations": len(rows)*35, "rows": rows, "profiles": profiles,
            "matched_title_queries": sorted({key for p in profiles for key in p["matches"]})}


def check_transport(response):
    if (type(response) is not transport.FetchResult or type(response.status) is not int
            or response.status != 200 or type(response.body) is not bytes
            or not 0 < len(response.body) <= transport.MAX_BODY
            or type(response.wire_bytes) is not int or not 0 < response.wire_bytes <= transport.MAX_BODY
            or type(response.wire_sha256) is not str or not transport.HEX.fullmatch(response.wire_sha256)
            or response.content_encoding not in ("identity", "gzip")):
        raise ValueError("invalid bounded source response")
    if response.content_encoding == "identity" and (
            response.wire_bytes != len(response.body) or response.wire_sha256 != transport.sha(response.body)):
        raise ValueError("identity wire/entity mismatch")


def verify(root):
    root = Path(root)
    if root.is_symlink() or not root.is_dir() or {p.name for p in root.iterdir()} != {"raw", "report.json", "receipt.json"}:
        raise ValueError("unexpected evidence inventory")
    raw_dir = root / "raw"
    if raw_dir.is_symlink() or not raw_dir.is_dir() or {p.name for p in raw_dir.iterdir()} != {key+".json" for key, _, _ in PANEL}:
        raise ValueError("unexpected raw inventory")
    receipt_raw = transport._bytes(root / "receipt.json", transport.MAX_BODY)
    receipt = transport.strict_json(receipt_raw, "receipt", max_bytes=transport.MAX_BODY)
    if (type(receipt) is not dict or set(receipt) != {"method", "provenance", "sources", "report_sha256"}
            or receipt["method"] != METHOD or receipt["provenance"] not in
            ("runtime_reported_not_independently_authenticated", "synthetic_injected_not_upstream_evidence")
            or type(receipt["sources"]) is not list or len(receipt["sources"]) != len(PANEL)
            or receipt_raw != encode(receipt)):
        raise ValueError("invalid receipt")
    bodies = {}
    wire_total = body_total = 0
    for (key, project, title), row in zip(PANEL, receipt["sources"]):
        raw = transport._bytes(raw_dir / (key+".json"), transport.MAX_BODY)
        fixed = {"id": key, "project": project, "title": title,
                 "endpoint": transport.endpoint(project, title, START, END),
                 "http_status": 200, "body_sha256": transport.sha(raw), "body_bytes": len(raw)}
        extra = {"requested_at", "retrieved_at", "wire_bytes", "wire_sha256", "content_encoding"}
        if type(row) is not dict or set(row) != set(fixed) | extra or any(row[k] != v for k, v in fixed.items()):
            raise ValueError("source receipt mismatch")
        start, end = [datetime.fromisoformat(row[k]) for k in ("requested_at", "retrieved_at")]
        if start.utcoffset() != timedelta(0) or end.utcoffset() != timedelta(0) or end < start or start.date() <= END:
            raise ValueError("invalid retrieval chronology")
        check_transport(transport.FetchResult(row["http_status"], raw, row["wire_bytes"],
                                             row["wire_sha256"], row["content_encoding"]))
        wire_total += row["wire_bytes"]
        body_total += len(raw)
        if max(wire_total, body_total) > transport.MAX_TOTAL:
            raise ValueError("aggregate size exceeded")
        bodies[key] = raw
    result = report(bodies)
    actual = transport._bytes(root / "report.json", transport.MAX_BODY)
    if actual != encode(result) or receipt["report_sha256"] != transport.sha(actual):
        raise ValueError("report replay mismatch")
    return result


def collect(destination, *, fetch=transport.fetch_once, pause=time.sleep):
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise ValueError("destination already exists")
    bodies, sources = {}, []
    wire_total = body_total = 0
    for key, project, title in PANEL:
        if sources:
            pause(transport.MIN_SPACING_SECONDS)
        url = transport.endpoint(project, title, START, END)
        requested = datetime.now(timezone.utc).isoformat()
        response = fetch(url)
        retrieved = datetime.now(timezone.utc).isoformat()
        check_transport(response)
        raw = response.body
        transport.parse_pageviews(raw, {"project": project, "title": title}, START, END)
        wire_total += response.wire_bytes
        body_total += len(raw)
        if max(wire_total, body_total) > transport.MAX_TOTAL:
            raise ValueError("aggregate size exceeded")
        bodies[key] = raw
        sources.append({"id": key, "project": project, "title": title, "endpoint": url,
                        "http_status": response.status, "requested_at": requested, "retrieved_at": retrieved,
                        "body_sha256": transport.sha(raw), "body_bytes": len(raw),
                        "wire_bytes": response.wire_bytes, "wire_sha256": response.wire_sha256,
                        "content_encoding": response.content_encoding})
    result = report(bodies)
    output = encode(result)
    receipt = {"method": METHOD, "sources": sources, "report_sha256": transport.sha(output),
               "provenance": "runtime_reported_not_independently_authenticated" if fetch is transport.fetch_once
               else "synthetic_injected_not_upstream_evidence"}
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        stage = Path(tmp) / "bundle"
        (stage / "raw").mkdir(parents=True)
        for key, raw in bodies.items():
            (stage / "raw" / (key+".json")).write_bytes(raw)
        (stage / "report.json").write_bytes(output)
        (stage / "receipt.json").write_bytes(encode(receipt))
        verify(stage)
        if destination.exists() or destination.is_symlink():
            raise ValueError("destination appeared during collection")
        stage.rename(destination)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("collect", "verify"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    result = collect(args.directory) if args.operation == "collect" else verify(args.directory)
    print(encode(result).decode(), end="")


if __name__ == "__main__":
    main()
