"""Build an additive, UNPUBLISHED Pages tree from a source-gated M1 candidate.

The existing M0 root remains byte-for-byte identical. A dated M1 atlas lives at
m1/. This module neither writes Git refs nor enables or deploys Pages.
Input directories must be exported trees, NOT working Git checkouts.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile

from tools.m1_publication_gate import (
    PublicationError, SCHEMA, canonical, compare_release, require_current_release,
    strict_object,
)
from tools.rolling_pageview_source import _atomic_new_dir

RELEASE_FILES = {"index.html", ".nojekyll", "release-manifest.json"}
# Exact reviewed release-workflow Git blobs only (including gh-pages PR #133).
# Preserve byte-exact versions during the M1 release transition. These are metadata,
# not manifest-listed M0 assets; unknown paths/modified bytes remain fatal.
APPROVED_RELEASE_METADATA_BLOBS = {
    ".github/workflows/m1-release-candidate.yml": frozenset({
        "5d1a217c713e428394e35eee2d5cbc659d92e5f5",
        "767601f69ef00c028b1f87459c1abb29784bbd8f",
        "826f45d83de5b601c7d48cbed168ae23c1d11a16",
        "d674555c610c9c29498d3656b8365672ff7978d4",
        "68bc227fb8eb3585cc5df301a74610ea57e4e84d",
        "f20477903f865c37a1a656b526a1872e0f3f35e3",
        "7c84b1b928e965457470cbb793292e2f176890cf",
        "a51e2fdfcba85c29e5a9d1c5c48608e484426294",
        "d09acd822e61d5ee4f5407f109409ecc7ec93e1f",
        "36347a41f0947094363af0110d7d471288fb5c0a",
        "ee2c404a40f8aa5fd5706b76e99df282744686bd",  # gh-pages PR #157, independently accepted
        "a28ebaadf15a11049e522e0ea251aae94cc13a13",  # gh-pages PR #166, independently accepted
        "04754345ea279586924728e27b4eff7aafffe7fe",  # gh-pages PR #169, separately accepted
        "a8a2179d5867e6272134e4fcbb10a24ec3abb1af",  # gh-pages PR #172, 35-day chart release independently accepted
        "6b384e147b8007f4d5563ce755117a45110c59b0",  # gh-pages PR #176, 4 Nov archive separately accepted
        "5a2a781a3eaeef2d1364d77ac9d893c342f2be6f",  # gh-pages PR #188, reviewed 5 Nov archive
        "9367914e916c1e2c2323e4e0bfa2940860d1d0e1",  # gh-pages PR #192, separately accepted slug-search archive
        "4aba9ae0d51143ad668057077aa8672d1e087427",  # gh-pages PR #195, independently accepted 6 Nov dated archive
        "e4b1a73dcfcdd70e14366c3d5a67121913a6a999",  # gh-pages PR #206, independently approved invariant native-review workflow
        "eb5a760838090f2a5cf89482a4bc85a400bcde6f",  # gh-pages PR #216, independently approved Chromium reliability fix
        "30a4eaa0e50f4343377f15fd4c9ad75f20c7600a",  # gh-pages PR #249, exact owner-approved 11 Nov release
        "158404b40c3822e5202cc7b901513b7cd1163976",  # gh-pages PR #361, exact native review 6093187851 and accepted gate 46062710851
        "5c4fbb89640d6d3d226cb5caad3b80152e88917e",  # gh-pages PR #460, exact native review 6294910134 and accepted gate 48735865808
        "ffedf1808bc58fbfb33b5106918ba80301d1d528",  # gh-pages PR #512, exact native approval 2026-12-17 and accepted gate 50114473878
        "4ac5defc7c0f13cd400bac2ec424688f7c01dd08",  # gh-pages PR #516, exact native review 6410567274 and accepted gate 50285934537 attempt 2
        "e91b22e13aea36dcade720ac677e7f826ecf7c52",  # gh-pages PR #517, exact native review 6422099543 and accepted gate 50337456961 attempt 2
        "6fcc4b4b7a916590140058b9737acabe21ed3738",  # gh-pages PR #538, exact native review 6466363491 and accepted gate 51135751833 attempt 2
        "53e730e2f59124266c17f367dcda4215cb194abc",  # gh-pages PR #550, exact native review 6492334668 and accepted gate 51509463862 attempt 2
        "92614fd8a9914ea3baa62cc2cbc7ebee41309b70",  # gh-pages PR #557, exact native review 6516403330 and accepted gate 51989756552 attempt 2
        "857d091d0a31d89ccbac5df63e7b82e865fd2565",  # gh-pages PR #559, exact native review 6564811567 and accepted gate 52037746093 attempt 2
    }),
}
# Workflow logic is pinned independently of the release manifest. The exact
# 6-Nov accepted gh-pages workflow is the reviewed template: ONLY its two
# identical 64-hex manifest-pin literals may change between releases.
# This is not blanket enrollment of new workflow code or new release heads.
# New template variants require a caller-supplied *independently accepted*
# current M1 manifest digest; deriving it from the same tree is not approval.
# Legacy exact blobs remain recognized for old accepted releases.
# See #199 and the accepted gh-pages PR #195.
REVIEWED_RELEASE_WORKFLOW_TEMPLATE_SHA256 = (
    "d7e6a907289a3f9750bf6235f5bbce80155c4bd0c81af8ccde08fd883851ed95"
)
_RELEASE_ASSIGNMENT = re.compile(rb'(?m)^          M1_PIN = "([0-9a-f]{64})"$')
_RELEASE_ARGUMENT = re.compile(rb'(?m)^            --accepted-manifest-sha256 ([0-9a-f]{64})$')
_RELEASE_PIN_PLACEHOLDER = b"0" * 64

# The separately reviewed two-date identity explorer is not a rolling M1
# pageview candidate member. Preserve its *exact* accepted gh-pages blob
# across refreshes; neither a matching filename nor a self-declared checksum
# is sufficient to admit new HTML into the public Pages tree.
# Provenance: gh-pages PR #153, m1/identity-20261105.html (Git blob SHA-1).
APPROVED_M1_SUPPLEMENT_BLOBS = {
    "identity-20261105.html": frozenset({
        "5dfa72c6caa846365e0143267c0446309df90a17",
    }),
}
HEX = re.compile(r"[0-9a-f]{64}\Z")
MAX_FILES = 100
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_TREE_BYTES = 24 * 1024 * 1024
# At most six previous M1 snapshots plus one byte-identical active alias
# stay under source-candidate-digest paths. The #12 migration adds three slots;
# independent file-count, per-file and aggregate byte limits still apply.
# Refuse further refreshes at either bound; never prune shared links silently.
MAX_RETAINED_M1_ARCHIVES = 6
ARCHIVE_PATH = re.compile(r"archives/([0-9a-f]{64})/(index\.html|\.nojekyll|release-manifest\.json)\Z")


def sha(data: bytes) -> str:
    return sha256(data).hexdigest()


def git_blob_sha1(data: bytes) -> str:
    """Identify exact GitHub-reviewed workflow bytes, including the blob header."""
    return sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def inventory(root: Path) -> dict[str, bytes]:
    """Read an exported tree strictly, rejecting links, specials and oversize."""
    if root.is_symlink() or not root.is_dir():
        raise PublicationError("expected an existing non-symlink exported tree")
    files: dict[str, bytes] = {}
    total = 0
    for node in root.rglob("*"):
        info = node.lstat()
        if stat.S_ISDIR(info.st_mode):
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise PublicationError("linked or non-regular publication member")
        relative = node.relative_to(root).as_posix()
        if relative.startswith(".git/") or relative == ".git":
            raise PublicationError("Git metadata is not publishable content")
        if info.st_size > MAX_FILE_BYTES or len(files) >= MAX_FILES:
            raise PublicationError("oversized publication member/inventory")
        data = node.read_bytes()
        if len(data) != info.st_size:
            raise PublicationError("publication input changed during reading")
        total += len(data)
        if total > MAX_TREE_BYTES:
            raise PublicationError("publication input exceeds total size limit")
        files[relative] = data
    return files


def _verify_reviewed_workflow_template(data: bytes, current_m1: bytes,
                                       accepted_current_manifest_sha256: str | None) -> None:
    """Allow a reviewed *unchanged* workflow with an externally accepted new pin.

    The two pin positions are the only variable bytes. This function cannot
    prove a GitHub head was reviewed: the caller must obtain its expected pin
    from separate native release acceptance, never from this input directory.
    """
    assignment = _RELEASE_ASSIGNMENT.findall(data)
    argument = _RELEASE_ARGUMENT.findall(data)
    # Report fingerprints and counts, never workflow text or pin values.
    identity = f"workflow git_blob={git_blob_sha1(data)}"
    if len(assignment) != 1 or len(argument) != 1:
        raise PublicationError(
            f"approved release metadata digest mismatch ({identity}; "
            f"assignment_slots={len(assignment)}; argument_slots={len(argument)})")
    if assignment[0] != argument[0]:
        raise PublicationError(f"release workflow manifest pin mismatch ({identity})")
    normalized = _RELEASE_ASSIGNMENT.sub(
        b'          M1_PIN = "' + _RELEASE_PIN_PLACEHOLDER + b'"', data)
    normalized = _RELEASE_ARGUMENT.sub(
        b"            --accepted-manifest-sha256 " + _RELEASE_PIN_PLACEHOLDER,
        normalized)
    normalized_digest = sha(normalized)
    if normalized_digest != REVIEWED_RELEASE_WORKFLOW_TEMPLATE_SHA256:
        raise PublicationError(
            f"unapproved release workflow logic/permissions ({identity}; "
            f"normalized_sha256={normalized_digest})")
    if (not isinstance(accepted_current_manifest_sha256, str)
            or HEX.fullmatch(accepted_current_manifest_sha256) is None
            or accepted_current_manifest_sha256 != assignment[0].decode("ascii")
            or sha(current_m1) != accepted_current_manifest_sha256):
        raise PublicationError(
            f"independently accepted current M1 manifest pin required ({identity})")


def verified_m0_root(files: dict[str, bytes],
                     accepted_current_manifest_sha256: str | None = None) -> None:
    if not {"index.html", ".nojekyll", "release-manifest.json"}.issubset(files):
        raise PublicationError("missing accepted M0 Pages root")
    if files[".nojekyll"]:
        raise PublicationError("unexpected root .nojekyll contents")
    manifest = strict_object(files["release-manifest.json"], "existing M0 manifest")
    expected = manifest.get("files_sha256")
    # Keep the M0 manifest strict for *served* root assets. A single
    # reviewed GitHub Actions file may coexist on gh-pages, but only when
    # its content is byte-for-byte the pinned accepted Git blob.
    metadata = set(files) & set(APPROVED_RELEASE_METADATA_BLOBS)
    for name in metadata:
        if git_blob_sha1(files[name]) in APPROVED_RELEASE_METADATA_BLOBS[name]:
            continue  # Previously approved exact legacy workflow bytes.
        if name != ".github/workflows/m1-release-candidate.yml":
            raise PublicationError("approved release metadata digest mismatch")
        _verify_reviewed_workflow_template(
            files[name], files.get("m1/release-manifest.json", b""),
            accepted_current_manifest_sha256)
    present = {k for k in files if k != "release-manifest.json" and not k.startswith("m1/")} - metadata
    if (manifest.get("status") != "UNPUBLISHED_STATIC_RELEASE_CANDIDATE"
            or not isinstance(expected, dict) or set(expected) != present):
        raise PublicationError("existing M0 manifest/inventory mismatch")
    for name in present:
        if not isinstance(expected[name], str) or not HEX.fullmatch(expected[name]):
            raise PublicationError("invalid existing M0 asset digest")
        if sha(files[name]) != expected[name]:
            raise PublicationError("existing M0 asset changed")


def verified_m1_candidate(files: dict[str, bytes], candidate_pin: str,
                          manifest_pin: str) -> dict:
    if set(files) != RELEASE_FILES or files[".nojekyll"]:
        raise PublicationError("unexpected M1 candidate inventory")
    if not isinstance(candidate_pin, str) or not HEX.fullmatch(candidate_pin):
        raise PublicationError("independent candidate SHA-256 pin required")
    if not isinstance(manifest_pin, str) or not HEX.fullmatch(manifest_pin):
        raise PublicationError("independent manifest SHA-256 pin required")
    raw = files["release-manifest.json"]
    if sha(raw) != manifest_pin:
        raise PublicationError("candidate manifest differs from accepted pin")
    manifest = strict_object(raw, "M1 release manifest")
    expected_keys = {"schema_version", "status", "dataset_id", "method_version",
                     "observation_end", "retrieved_at", "candidate_sha256", "html_sha256",
                     "source_receipt_sha256", "source_seed_sha256", "series",
                     "daily_observations"}
    if set(manifest) != expected_keys or raw != canonical(manifest):
        raise PublicationError("noncanonical or incompatible M1 manifest")
    if (manifest["schema_version"] != SCHEMA or
            manifest["status"] != "DATED_ARCHIVE_NOT_LIVE" or
            type(manifest["series"]) is not int or manifest["series"] != 20 or
            type(manifest["daily_observations"]) is not int or
            manifest["daily_observations"] != 700 or
            not isinstance(manifest["dataset_id"], str) or
            not manifest["dataset_id"] or
            manifest["method_version"] != "v0-empirical-35d"):
        raise PublicationError("M1 source scope or method incompatible")
    for field in ("candidate_sha256", "html_sha256", "source_receipt_sha256", "source_seed_sha256"):
        if not isinstance(manifest[field], str) or not HEX.fullmatch(manifest[field]):
            raise PublicationError("invalid M1 source/asset digest")
    if manifest["candidate_sha256"] != candidate_pin or sha(files["index.html"]) != manifest["html_sha256"]:
        raise PublicationError("M1 candidate/source or HTML digest mismatch")
    try:
        observed = date.fromisoformat(manifest["observation_end"])
        retrieval_text = manifest["retrieved_at"]
        when = datetime.fromisoformat(retrieval_text.replace("Z", "+00:00"))
        # A pinned hash does not make a malformed or temporally impossible
        # release trustworthy. Require exact UTC notation and a retrieval after
        # the complete observation day (not a claim about provider freshness).
        if (manifest["observation_end"] != observed.isoformat() or
                re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", retrieval_text) is None or
                when.utcoffset() != timedelta(0) or
                # Compare dates instead of adding a day: 9999-12-31 must
                # fail closed rather than overflow the supported date range.
                when.date() <= observed):
            raise ValueError("noncanonical or premature retrieval")
    except (TypeError, ValueError, AttributeError) as exc:
        raise PublicationError("invalid M1 observation/retrieval date") from exc
    return manifest


def reviewed_m1_supplements(old_m1: dict[str, bytes]) -> dict[str, bytes]:
    """Accept only separately reviewed extras, not arbitrary M1 files."""
    extras = {name: data for name, data in old_m1.items()
              if name not in RELEASE_FILES}
    if not set(extras) <= set(APPROVED_M1_SUPPLEMENT_BLOBS):
        raise PublicationError("unapproved M1 supplemental inventory")
    for name, data in extras.items():
        if git_blob_sha1(data) not in APPROVED_M1_SUPPLEMENT_BLOBS[name]:
            raise PublicationError("reviewed M1 supplement digest mismatch")
    return extras


def verified_m1_archives(old_m1: dict[str, bytes], active: dict) -> tuple[dict[str, bytes], set[str]]:
    """Validate exact retained HTML/manifest pairs, not merely folder names.

    Paths are keyed by the accepted source-candidate SHA-256, never by mutable
    titles or retrieval dates. Archives remain byte-exact and inert; the
    release workflow must still independently accept any new current version.
    """
    members: dict[str, dict[str, bytes]] = {}
    for name, data in old_m1.items():
        if not name.startswith("archives/"):
            continue
        match = ARCHIVE_PATH.fullmatch(name)
        if match is None:
            raise PublicationError("unrecognized M1 archive member")
        key, leaf = match.groups()
        members.setdefault(key, {})[leaf] = data
    if len(set(members) - {active["candidate_sha256"]}) > MAX_RETAINED_M1_ARCHIVES:
        raise PublicationError("M1 archive retention budget exceeded")
    for key, files in members.items():
        if set(files) != RELEASE_FILES:
            raise PublicationError("incomplete M1 archive")
        old = verified_m1_candidate(files, key, sha(files["release-manifest.json"]))
        if key == active["candidate_sha256"]:
            # An active immutable alias must match every byte of the root.
            if any(files[leaf] != old_m1[leaf] for leaf in RELEASE_FILES):
                raise PublicationError("current M1 immutable alias differs from active release")
        elif compare_release(old, active) != "NEWER_CANDIDATE_STILL_REQUIRES_PUBLICATION_APPROVAL":
            raise PublicationError("M1 archive must precede current release")
    return ({name: data for name, data in old_m1.items()
             if name.startswith("archives/")}, set(members))


def stage_overlay(current_pages: Path, candidate: Path, destination: Path,
                  expected_candidate_sha256: str,
                  expected_manifest_sha256: str,
                  accepted_current_manifest_sha256: str | None = None) -> dict:
    """Stage a brand-new Pages tree, keeping the previously accepted one intact."""
    if current_pages.resolve() == candidate.resolve():
        raise PublicationError("current release and M1 candidate cannot be the same tree")
    if destination.exists() or destination.is_symlink():
        raise PublicationError("refusing to overwrite an existing stage")
    if not destination.parent.is_dir() or destination.parent.is_symlink():
        raise PublicationError("stage parent must be an existing real directory")
    original = inventory(current_pages)
    accepted = inventory(candidate)
    verified_m0_root(original, accepted_current_manifest_sha256)
    proposed = verified_m1_candidate(accepted, expected_candidate_sha256,
                                     expected_manifest_sha256)
    require_current_release(proposed)
    old_m1 = {k[3:]: value for k, value in original.items() if k.startswith("m1/")}
    # Validate separately reviewed public pages before comparing the strict,
    # three-file rolling release. Never let supplements modify its manifest.
    non_archived_m1 = {name: data for name, data in old_m1.items()
                       if not name.startswith("archives/")}
    supplements = reviewed_m1_supplements(non_archived_m1)
    old_release = {name: old_m1[name] for name in RELEASE_FILES if name in old_m1}
    archives: dict[str, bytes] = {}
    archive_keys: set[str] = set()
    if old_m1:
        old_manifest_sha = sha(old_release.get("release-manifest.json", b""))
        previous = verified_m1_candidate(old_release, old_release.get("release-manifest.json") and
                                         strict_object(old_release["release-manifest.json"], "old M1").get("candidate_sha256"),
                                         old_manifest_sha)
        archives, archive_keys = verified_m1_archives(old_m1, previous)
        decision = compare_release(previous, proposed)
        if decision == "UNCHANGED_ALREADY_CURRENT":
            raise PublicationError("unchanged M1 release; no new staging necessary")
        if proposed["candidate_sha256"] in archive_keys | {previous["candidate_sha256"]}:
            raise PublicationError("M1 source candidate digest reused across releases")
        if len(archive_keys - {previous["candidate_sha256"]}) >= MAX_RETAINED_M1_ARCHIVES:
            raise PublicationError("M1 archive retention budget exhausted; explicit review required")
        # Preserve the previously accepted mutable M1 bytes exactly once.
        # This happens only after validating both releases and existing archives.
        for leaf in RELEASE_FILES:
            archives[f"archives/{previous['candidate_sha256']}/{leaf}"] = old_release[leaf]
        archive_keys.add(previous["candidate_sha256"])
    else:
        decision = compare_release(None, proposed)
    # Staging the current alias makes its durable Share URL usable immediately.
    # Its accepted bytes are identical to the mutable root; no re-rendering.
    for leaf in RELEASE_FILES:
        archives[f"archives/{proposed['candidate_sha256']}/{leaf}"] = accepted[leaf]
    archive_keys.add(proposed["candidate_sha256"])
    output = {k: v for k, v in original.items() if not k.startswith("m1/")}
    output.update({"m1/" + key: data for key, data in accepted.items()})
    output.update({"m1/" + key: data for key, data in supplements.items()})
    output.update({"m1/" + key: data for key, data in archives.items()})
    if len(output) > MAX_FILES or sum(map(len, output.values())) > MAX_TREE_BYTES:
        raise PublicationError("overlay exceeds publication size/inventory budget")
    temp = Path(tempfile.mkdtemp(prefix=".dayflare-pages-", dir=destination.parent))
    try:
        for name, data in sorted(output.items()):
            target = temp / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        if inventory(temp) != output:
            raise PublicationError("staged overlay does not match accepted input bytes")
        if inventory(current_pages) != original or inventory(candidate) != accepted:
            raise PublicationError("publication inputs changed while staging")
        _atomic_new_dir(temp, destination)
    finally:
        if temp.exists():
            shutil.rmtree(temp)
    return {"status": "STAGED_NOT_DEPLOYED", "decision": decision,
            "m0_files_preserved": len(original) - len(old_m1),
            "m1_supplements_preserved": len(supplements),
            "m1_archived_releases_retained": len(archive_keys) - 1,
            "m1_candidate_sha256": expected_candidate_sha256,
            "m1_manifest_sha256": expected_manifest_sha256,
            "observation_end": proposed["observation_end"]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current-pages", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--expected-candidate-sha256", required=True)
    parser.add_argument("--expected-manifest-sha256", required=True)
    parser.add_argument(
        "--accepted-current-manifest-sha256",
        help="Independently accepted gh-pages M1 manifest digest (required for "
             "a new reviewed-template workflow variant; never trust the tree's own hash)")
    args = parser.parse_args(argv)
    try:
        result = stage_overlay(args.current_pages, args.candidate, args.destination,
                               args.expected_candidate_sha256,
                               args.expected_manifest_sha256,
                               args.accepted_current_manifest_sha256)
    except (PublicationError, OSError) as exc:
        print(f"NOT_DEPLOYED: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
