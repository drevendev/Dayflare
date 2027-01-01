"""Synthetic-only overlay unit tests; no Pages deployment or Wikimedia claim."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.m1_publication_gate import PublicationError, SCHEMA, canonical
import tools.m1_pages_overlay as overlay
from tools.m1_pages_overlay import (
    APPROVED_M1_SUPPLEMENT_BLOBS, APPROVED_RELEASE_METADATA_BLOBS,
    git_blob_sha1, inventory, sha, stage_overlay, verified_m0_root,
)


def m1_manifest(end="2026-10-25", retrieved="2026-10-28T15:33:50Z", c="a" * 64,
                html=b"M1 synthetic HTML", seed="c" * 64) -> dict:
    return {"schema_version": SCHEMA, "status": "DATED_ARCHIVE_NOT_LIVE",
            "dataset_id": "synthetic-" + end + "-" + retrieved,
            "method_version": "v0-empirical-35d", "observation_end": end,
            "retrieved_at": retrieved, "candidate_sha256": c,
            "html_sha256": sha(html), "source_receipt_sha256": "b" * 64,
            "source_seed_sha256": seed, "series": 20,
            "daily_observations": 700}


def write_m0(root: Path) -> None:
    (root / "evidence").mkdir(parents=True)
    files = {"index.html": b"M0 validated static site", ".nojekyll": b"",
             "styles.css": b"M0 style", "evidence/source.txt": b"M0 evidence"}
    for name, data in files.items():
        (root / name).write_bytes(data)
    (root / "release-manifest.json").write_text(json.dumps({
        "status": "UNPUBLISHED_STATIC_RELEASE_CANDIDATE",
        "files_sha256": {n: sha(d) for n, d in files.items()}}), encoding="utf-8")


def write_m1(root: Path, **kwargs) -> tuple[str, str]:
    root.mkdir(parents=True, exist_ok=True)
    html = b"M1 synthetic HTML" + kwargs.pop("suffix", b"")
    manifest = m1_manifest(html=html, **kwargs)
    (root / "index.html").write_bytes(html)
    (root / ".nojekyll").write_bytes(b"")
    raw = canonical(manifest)
    (root / "release-manifest.json").write_bytes(raw)
    return manifest["candidate_sha256"], sha(raw)


def reviewed_template_fixture(pin: str) -> bytes:
    """Artificial workflow with precisely the two permitted variable locations."""
    assert len(pin) == 64
    return (b"name: invariant read-only release acceptance\n"
            + b'          M1_PIN = "' + pin.encode("ascii") + b'"\n'
            + b"            --accepted-manifest-sha256 " + pin.encode("ascii")
            + b"\npermissions: contents-read-only\n")

class M1PagesOverlayTests(unittest.TestCase):
    def setUp(self):
        self.context = tempfile.TemporaryDirectory()
        self.addCleanup(self.context.cleanup)
        self.base = Path(self.context.name)
        self.m0 = self.base / "accepted-gh-pages"
        self.m0.mkdir()
        write_m0(self.m0)
        self.candidate = self.base / "gated-m1"
        self.pin, self.manifest_pin = write_m1(self.candidate)
        self.dest = self.base / "new-unpublished-tree"

    def stage(self, **kw):
        return stage_overlay(kw.get("root", self.m0), kw.get("candidate", self.candidate),
                             kw.get("dest", self.dest), kw.get("pin", self.pin),
                             kw.get("manifest_pin", self.manifest_pin))

    def test_future_retrieval_does_not_replace_last_valid_m1_pages(self):
        self.stage()
        prior = inventory(self.dest)
        current = datetime.now(timezone.utc)
        future_end = (current + timedelta(days=2)).date().isoformat()
        future_retrieval = (current + timedelta(days=3)).replace(
            microsecond=0).isoformat().replace("+00:00", "Z")
        proposed = self.base / "future-candidate"
        pin, manifest_pin = write_m1(proposed, end=future_end,
                                     retrieved=future_retrieval, c="d" * 64)
        target = self.base / "future-overlay"
        with self.assertRaisesRegex(PublicationError, "observation day is not complete"):
            stage_overlay(self.dest, proposed, target, pin, manifest_pin)
        self.assertFalse(target.exists())
        self.assertEqual(inventory(self.dest), prior)

    def test_first_additive_stage_preserves_every_m0_byte_and_no_public_claim(self):
        original = inventory(self.m0)
        result = self.stage()
        self.assertEqual(result["status"], "STAGED_NOT_DEPLOYED")
        self.assertIn("REQUIRES_SEPARATE", result["decision"])
        self.assertEqual({k: v for k, v in inventory(self.dest).items()
                          if not k.startswith("m1/")}, original)
        self.assertEqual((self.dest / "m1/index.html").read_bytes(),
                         (self.candidate / "index.html").read_bytes())
        self.assertEqual(inventory(self.m0), original)
        self.assertEqual(set((self.dest / "m1").iterdir()),
                         {self.dest / "m1/index.html", self.dest / "m1/.nojekyll",
                          self.dest / "m1/release-manifest.json", self.dest / "m1/archives"})
        for leaf in overlay.RELEASE_FILES:
            self.assertEqual((self.dest / "m1/archives" / self.pin / leaf).read_bytes(),
                             (self.dest / "m1" / leaf).read_bytes())

    def test_dec24_exact_reviewed_release_workflow_is_admitted(self):
        path = ".github/workflows/m1-release-candidate.yml"
        # #550 native approval 6492334668; landed gh-pages 6a82893.
        self.assertIn("53e730e2f59124266c17f367dcda4215cb194abc",
                      APPROVED_RELEASE_METADATA_BLOBS[path])

    def test_dec26_exact_reviewed_comparison_language_workflow_is_admitted(self):
        path = ".github/workflows/m1-release-candidate.yml"
        # #557 native approval 6516403330; landed gh-pages 33bb608.
        self.assertIn("92614fd8a9914ea3baa62cc2cbc7ebee41309b70",
                      APPROVED_RELEASE_METADATA_BLOBS[path])

    def test_dec30_exact_reviewed_one_request_csv_workflow_is_admitted(self):
        path = ".github/workflows/m1-release-candidate.yml"
        # #559 native approval 6564811567; landed gh-pages f01f1a5.
        self.assertIn("857d091d0a31d89ccbac5df63e7b82e865fd2565",
                      APPROVED_RELEASE_METADATA_BLOBS[path])

    def test_pinned_release_workflow_metadata_is_preserved_as_non_m0(self):
        path = ".github/workflows/m1-release-candidate.yml"
        data = b"name: synthetic read-only release acceptance\n"
        workflow = self.m0 / path
        workflow.parent.mkdir(parents=True)
        workflow.write_bytes(data)
        with patch.dict(APPROVED_RELEASE_METADATA_BLOBS,
                        {path: frozenset({git_blob_sha1(data)})}, clear=True):
            original = inventory(self.m0)
            self.stage()
            output = inventory(self.dest)
            self.assertEqual(output[path], data)
            self.assertEqual({k: v for k, v in output.items()
                              if not k.startswith("m1/")}, original)
            self.assertEqual(inventory(self.m0), original)

    def test_transition_accepts_only_five_exact_reviewed_metadata_blobs(self):
        path = ".github/workflows/m1-release-candidate.yml"
        first = b"name: reviewed read-only acceptance v1\\n"
        second = b"name: reviewed read-only acceptance v2\\n"
        third = b"name: reviewed read-only acceptance v3\\n"
        fourth = b"name: reviewed read-only acceptance v4\\n"
        fifth = b"name: reviewed read-only acceptance v5\\n"
        workflow = self.m0 / path
        workflow.parent.mkdir(parents=True)
        with patch.dict(APPROVED_RELEASE_METADATA_BLOBS,
                        {path: frozenset({git_blob_sha1(first), git_blob_sha1(second),
                                          git_blob_sha1(third), git_blob_sha1(fourth),
                                          git_blob_sha1(fifth)})},
                        clear=True):
            for accepted in (first, second, third, fourth, fifth):
                workflow.write_bytes(accepted)
                verified_m0_root(inventory(self.m0))
            workflow.write_bytes(second + b"# unreviewed mutation\\n")
            with self.assertRaisesRegex(PublicationError, "metadata digest mismatch"):
                verified_m0_root(inventory(self.m0))

    def test_three_successive_fixed_native_review_workflow_transitions(self):
        # Synthetic stand-in for the single exact gh-pages PR #206 Git blob:
        # its bytes MUST remain unchanged while independently pinned M1
        # manifest revisions advance. No per-release Python or YAML edits.
        path = ".github/workflows/m1-release-candidate.yml"
        invariant = (b"name: reviewed native approval gate\\n"
                     b"permissions: contents-read-only\\n")
        pinned = git_blob_sha1(invariant)
        self.stage()
        current = self.dest
        workflow = current / path
        workflow.parent.mkdir(parents=True, exist_ok=True)
        workflow.write_bytes(invariant)
        with patch.dict(APPROVED_RELEASE_METADATA_BLOBS,
                        {path: frozenset({pinned})}, clear=True):
            for index, end in enumerate(("2026-11-01", "2026-11-02", "2026-11-03")):
                candidate = self.base / f"fixed-candidate-{index}"
                candidate_pin, manifest_pin = write_m1(
                    candidate, end=end, retrieved="2026-11-05T15:33:50Z",
                    c=chr(ord("d") + index) * 64,
                    suffix=f" fixed revision {index}".encode("ascii"))
                target = self.base / f"fixed-stage-{index}"
                before = inventory(current)
                result = stage_overlay(current, candidate, target,
                                       candidate_pin, manifest_pin)
                self.assertEqual(result["status"], "STAGED_NOT_DEPLOYED")
                self.assertEqual(result["observation_end"], end)
                self.assertEqual(inventory(current), before)
                self.assertEqual((target / path).read_bytes(), invariant)
                current = target

            # The newly reviewed workflow is trusted by its *exact* Git
            # blob. Neither rehashing its manifest nor relaxing permissions
            # can silently enroll changed workflow code.
            future = self.base / "fixed-candidate-4"
            new_pin, new_manifest = write_m1(
                future, end="2026-11-04", retrieved="2026-11-06T15:33:50Z",
                c="a" * 64)
            for index, changed in enumerate((
                invariant + b"# unreviewed edit\\n",
                invariant.replace(b"contents-read-only", b"contents-write"),
            )):
                (current / path).write_bytes(changed)
                denied = self.base / f"fixed-denied-{index}"
                with self.assertRaisesRegex(
                        PublicationError, "approved release metadata digest mismatch"):
                    stage_overlay(current, future, denied, new_pin, new_manifest)
                self.assertFalse(denied.exists())
            (current / path).write_bytes(invariant)
            extra = current / ".github/workflows/unreviewed.yml"
            extra.write_bytes(b"name: unapproved\\n")
            denied = self.base / "fixed-denied-extra"
            with self.assertRaisesRegex(PublicationError, "M0 manifest/inventory mismatch"):
                stage_overlay(current, future, denied, new_pin, new_manifest)
            self.assertFalse(denied.exists())

    def test_three_successive_reviewed_workflow_pin_transitions(self):
        # A reviewed static workflow needs no Python allowlist/cardinality update
        # for each new accepted manifest. Every transition needs a separate pin.
        self.stage()
        current = self.dest
        template_pin = sha(reviewed_template_fixture("0" * 64))
        with patch.object(overlay, "REVIEWED_RELEASE_WORKFLOW_TEMPLATE_SHA256",
                          template_pin):
            for index, end in enumerate(("2026-11-01", "2026-11-02", "2026-11-03")):
                previous_pin = sha((current / "m1/release-manifest.json").read_bytes())
                workflow = current / ".github/workflows/m1-release-candidate.yml"
                workflow.parent.mkdir(parents=True, exist_ok=True)
                reviewed_bytes = reviewed_template_fixture(previous_pin)
                workflow.write_bytes(reviewed_bytes)

                candidate = self.base / f"next-candidate-{index}"
                candidate_pin, candidate_manifest_pin = write_m1(
                    candidate, end=end, retrieved="2026-11-05T15:33:50Z",
                    c=chr(ord("d") + index) * 64,
                    suffix=f" revision {index}".encode("ascii"))
                next_tree = self.base / f"next-tree-{index}"
                with self.assertRaisesRegex(
                        PublicationError, "independently accepted current M1 manifest pin"):
                    stage_overlay(current, candidate, next_tree, candidate_pin,
                                  candidate_manifest_pin)
                self.assertFalse(next_tree.exists())
                with self.assertRaisesRegex(
                        PublicationError, "independently accepted current M1 manifest pin"):
                    stage_overlay(current, candidate, next_tree, candidate_pin,
                                  candidate_manifest_pin, "f" * 64)
                self.assertFalse(next_tree.exists())
                result = stage_overlay(
                    current, candidate, next_tree, candidate_pin,
                    candidate_manifest_pin, previous_pin)
                self.assertEqual(result["status"], "STAGED_NOT_DEPLOYED")
                self.assertEqual(result["observation_end"], end)
                self.assertEqual((next_tree /
                                  ".github/workflows/m1-release-candidate.yml").read_bytes(),
                                 reviewed_bytes)
                self.assertEqual((next_tree / "m1/release-manifest.json").read_bytes(),
                                 (candidate / "release-manifest.json").read_bytes())
                current = next_tree

    def test_future_workflow_template_rejects_logic_and_rehashed_self_approval(self):
        self.stage()
        current = self.dest
        workflow = current / ".github/workflows/m1-release-candidate.yml"
        workflow.parent.mkdir(parents=True, exist_ok=True)
        accepted = sha((current / "m1/release-manifest.json").read_bytes())
        original = reviewed_template_fixture(accepted)
        with patch.object(overlay, "REVIEWED_RELEASE_WORKFLOW_TEMPLATE_SHA256",
                          sha(reviewed_template_fixture("0" * 64))):
            workflow.write_bytes(original)
            verified_m0_root(inventory(current), accepted)
            for modified in (
                original + b"\\npermissions: contents-write\\n",
                original.replace(b"contents-read-only", b"contents-write", 1),
                original.replace(b"--accepted-manifest-sha256 " + accepted.encode(),
                                 b"--accepted-manifest-sha256 " + b"a" * 64),
            ):
                workflow.write_bytes(modified)
                with self.assertRaisesRegex(PublicationError,
                                            "workflow logic/permissions|workflow manifest pin"):
                    verified_m0_root(inventory(current), accepted)
            workflow.write_bytes(original)
            old_m1 = (current / "m1/release-manifest.json").read_bytes()
            forged = json.loads(old_m1)
            forged["dataset_id"] = "self-rehashed-not-reviewed"
            forged_bytes = canonical(forged)
            (current / "m1/release-manifest.json").write_bytes(forged_bytes)
            workflow.write_bytes(reviewed_template_fixture(sha(forged_bytes)))
            with self.assertRaisesRegex(
                    PublicationError, "independently accepted current M1 manifest pin"):
                verified_m0_root(inventory(current), accepted)
            # A fabricated pin derived solely from the same input is not a
            # legitimate approval. Only separately reviewed native provenance
            # can supply the expected pin in an actual release operation.
            self.assertNotEqual(sha(forged_bytes), accepted)
            self.assertFalse((self.base / "unapproved-target").exists())

    def test_reviewed_release_workflow_pins_are_bounded(self):
        path = ".github/workflows/m1-release-candidate.yml"
        reviewed = APPROVED_RELEASE_METADATA_BLOBS[path]
        self.assertEqual(len(reviewed), 29)
        self.assertIn("6fcc4b4b7a916590140058b9737acabe21ed3738", reviewed)
        self.assertIn("68bc227fb8eb3585cc5df301a74610ea57e4e84d", reviewed)
        self.assertIn("f20477903f865c37a1a656b526a1872e0f3f35e3", reviewed)
        self.assertIn("7c84b1b928e965457470cbb793292e2f176890cf", reviewed)
        self.assertIn("a51e2fdfcba85c29e5a9d1c5c48608e484426294", reviewed)
        self.assertIn("d674555c610c9c29498d3656b8365672ff7978d4", reviewed)
        self.assertIn("36347a41f0947094363af0110d7d471288fb5c0a", reviewed)
        # PR #157 was accepted on gh-pages with an exact workflow blob.
        self.assertIn("ee2c404a40f8aa5fd5706b76e99df282744686bd", reviewed)
        # PR #166 has a separately accepted read-only gh-pages workflow.
        self.assertIn("a28ebaadf15a11049e522e0ea251aae94cc13a13", reviewed)
        # PR #169's read-only workflow was separately accepted with four CSV routes.
        self.assertIn("04754345ea279586924728e27b4eff7aafffe7fe", reviewed)
        self.assertIn("a8a2179d5867e6272134e4fcbb10a24ec3abb1af", reviewed)
        self.assertIn("6b384e147b8007f4d5563ce755117a45110c59b0", reviewed)
        # Accepted PR #188 updated only its pinned manifest and strict dated-browser assertions.
        self.assertIn("5a2a781a3eaeef2d1364d77ac9d893c342f2be6f", reviewed)
        # Independently accepted gh-pages PR #192 (Wikipedia slug-search archive).
        self.assertIn("9367914e916c1e2c2323e4e0bfa2940860d1d0e1", reviewed)
        # Independently accepted gh-pages PR #195 (6 Nov EN/RU 35-day archive).
        self.assertIn("4aba9ae0d51143ad668057077aa8672d1e087427", reviewed)
        # PR #206 is an independently approved, invariant, native-review workflow.
        self.assertIn("e4b1a73dcfcdd70e14366c3d5a67121913a6a999", reviewed)
        # PR #216 was independently approved, merged, and read back on gh-pages.
        # Exact Chromium-install fix only; the list must not trust arbitrary workflow edits.
        self.assertIn("eb5a760838090f2a5cf89482a4bc85a400bcde6f", reviewed)
        # PR #249 independently approved the exact gh-pages release workflow blob.
        # Any changed byte must continue to fail the metadata digest gate.
        self.assertIn("30a4eaa0e50f4343377f15fd4c9ad75f20c7600a", reviewed)
        # PR #361: exact read-only workflow accepted on gh-pages 72b225f.
        self.assertIn("158404b40c3822e5202cc7b901513b7cd1163976", reviewed)
        # PR #460: reviewed and landed Nov 23 weekday report workflow, not an arbitrary template.
        self.assertIn("5c4fbb89640d6d3d226cb5caad3b80152e88917e", reviewed)
        self.assertIn("ffedf1808bc58fbfb33b5106918ba80301d1d528", reviewed)  # independently reviewed #512
        self.assertIn("4ac5defc7c0f13cd400bac2ec424688f7c01dd08", reviewed)  # independently reviewed #516
        self.assertIn("e91b22e13aea36dcade720ac677e7f826ecf7c52", reviewed)  # independently reviewed #517
        self.assertEqual(len(reviewed), len(set(reviewed)))

    def test_atlas_jumps_pin_does_not_authorize_self_asserted_workflow(self):
        path = ".github/workflows/m1-release-candidate.yml"
        reviewed = "ffedf1808bc58fbfb33b5106918ba80301d1d528"
        files = inventory(self.m0)
        # A claimed reviewed blob and a matching pair of manifest pins do not
        # authenticate modified workflow logic, even with an external pin.
        manifest = (self.candidate / "release-manifest.json").read_bytes()
        manifest_pin = sha(manifest)
        files["m1/release-manifest.json"] = manifest
        files[path] = (reviewed_template_fixture(manifest_pin)
                       + b"# claimed approved blob: " + reviewed.encode("ascii") + b"\n")
        self.assertIn(reviewed, APPROVED_RELEASE_METADATA_BLOBS[path])
        self.assertNotIn(git_blob_sha1(files[path]), APPROVED_RELEASE_METADATA_BLOBS[path])
        with self.assertRaisesRegex(PublicationError, "unapproved release workflow logic/permissions"):
            verified_m0_root(files, manifest_pin)
        self.assertFalse(self.dest.exists())

    def test_unrecognized_workflow_rejected_by_real_metadata_allowlist(self):
        workflow = self.m0 / ".github/workflows/m1-release-candidate.yml"
        workflow.parent.mkdir(parents=True)
        workflow.write_bytes(b"name: unreviewed release acceptance\npermissions: contents-write\n")
        with self.assertRaisesRegex(PublicationError, "metadata digest mismatch"):
            self.stage()
        self.assertFalse(self.dest.exists())

    def test_rejected_workflow_reports_safe_fingerprints_and_slot_counts(self):
        path = ".github/workflows/m1-release-candidate.yml"
        workflow = self.m0 / path
        workflow.parent.mkdir(parents=True)
        marker = b"private-test-marker-not-for-diagnostics"
        pin = "a" * 64
        template = reviewed_template_fixture(pin)
        cases = (
            (b"# " + marker + b"\n", "metadata digest mismatch",
             ("assignment_slots=0", "argument_slots=0")),
            (template + template + b"# " + marker + b"\n",
             "metadata digest mismatch", ("assignment_slots=2", "argument_slots=2")),
            (template.replace(b"--accepted-manifest-sha256 " + pin.encode("ascii"),
                              b"--accepted-manifest-sha256 " + b"b" * 64),
             "manifest pin mismatch", ()),
            (template + b"# " + marker + b"\n", "logic/permissions",
             ("normalized_sha256=" + sha(reviewed_template_fixture("0" * 64)
                                          + b"# " + marker + b"\n"),)),
        )
        for data, reason, details in cases:
            with self.subTest(reason=reason, details=details):
                workflow.write_bytes(data)
                before = inventory(self.m0)
                with self.assertRaises(PublicationError) as error:
                    self.stage()
                message = str(error.exception)
                self.assertIn(reason, message)
                self.assertIn("git_blob=" + git_blob_sha1(data), message)
                for detail in details:
                    self.assertIn(detail, message)
                self.assertNotIn(marker.decode("ascii"), message)
                self.assertNotIn(pin, message)
                self.assertFalse(self.dest.exists())
                self.assertEqual(inventory(self.m0), before)

    def test_changed_or_unapproved_release_workflow_fails_closed(self):
        path = ".github/workflows/m1-release-candidate.yml"
        data = b"name: synthetic read-only release acceptance\n"
        workflow = self.m0 / path
        workflow.parent.mkdir(parents=True)
        workflow.write_bytes(data)
        with patch.dict(APPROVED_RELEASE_METADATA_BLOBS,
                        {path: frozenset({git_blob_sha1(data)})}, clear=True):
            workflow.write_bytes(data + b"# mutation\n")
            with self.assertRaisesRegex(PublicationError, "metadata digest mismatch"):
                self.stage()
            self.assertFalse(self.dest.exists())

            workflow.write_bytes(data)
            extra = self.m0 / ".github/workflows/unapproved.yml"
            extra.write_bytes(b"name: unreviewed workflow\n")
            with self.assertRaisesRegex(PublicationError, "M0 manifest/inventory mismatch"):
                self.stage()
            self.assertFalse(self.dest.exists())

            extra.unlink()
            (self.m0 / "styles.css").write_bytes(b"tampered M0")
            with self.assertRaisesRegex(PublicationError, "M0 asset changed"):
                self.stage()
            self.assertFalse(self.dest.exists())

    def test_staging_refuses_existing_target_without_modifying_inputs(self):
        self.dest.mkdir()
        marker = self.dest / "sentinel"
        marker.write_bytes(b"keep")
        with self.assertRaisesRegex(PublicationError, "overwrite"):
            self.stage()
        self.assertEqual(marker.read_bytes(), b"keep")

    def test_independent_pin_and_exact_html_required(self):
        for wrong in (dict(pin="0" * 64), dict(manifest_pin="0" * 64)):
            with self.subTest(wrong=wrong), self.assertRaises(PublicationError):
                self.stage(**wrong)
            self.assertFalse(self.dest.exists())
        (self.candidate / "index.html").write_bytes(b"altered")
        with self.assertRaisesRegex(PublicationError, "digest mismatch"):
            self.stage()
        self.assertFalse(self.dest.exists())

    def test_corrupt_m0_is_not_replaced(self):
        (self.m0 / "styles.css").write_bytes(b"corrupted")
        with self.assertRaisesRegex(PublicationError, "M0 asset changed"):
            self.stage()
        self.assertFalse(self.dest.exists())

    def test_input_links_extra_candidate_and_malformed_manifest_refused(self):
        (self.candidate / "extra.js").write_bytes(b"extra")
        with self.assertRaisesRegex(PublicationError, "candidate inventory"):
            self.stage()
        (self.candidate / "extra.js").unlink()
        (self.m0 / "linked.txt").symlink_to(self.m0 / "index.html")
        with self.assertRaisesRegex(PublicationError, "linked"):
            self.stage()
        (self.m0 / "linked.txt").unlink()
        (self.candidate / "release-manifest.json").write_text('{"x":1,"x":2}')
        with self.assertRaisesRegex(PublicationError, "accepted pin"):
            self.stage()
        self.assertFalse(self.dest.exists())

    def test_m1_manifest_dates_must_be_canonical_and_temporally_possible(self):
        original_m0 = inventory(self.m0)
        for observation, retrieval in (
            ("2026-10-25", "2026-10-25T23:59:59Z"),  # observation still in progress
            ("2026-10-25", "2026-10-24T00:00:00Z"),  # retrieval predates data
            ("20261025", "2026-10-28T15:33:50Z"),   # alternate date syntax
            ("2026-W43-7", "2026-10-28T15:33:50Z"), # ISO week date
            ("2026-10-25", "2026-10-28T15:33:50+00:00"),  # noncanonical UTC
            ("2026-10-25", "2026-10-28T15:33:50.000Z"),   # subsecond precision
            ("2026-10-25", "2026-10-28T17:33:50+02:00"),  # timezone offset
            ("2026-02-30", "2026-10-28T15:33:50Z"),  # impossible date
            ("9999-12-31", "9999-12-31T23:59:59Z"),  # max-year overflow guard
        ):
            with self.subTest(observation=observation, retrieval=retrieval):
                raw = canonical(m1_manifest(end=observation, retrieved=retrieval))
                (self.candidate / "release-manifest.json").write_bytes(raw)
                # Even a matching caller-provided manifest pin is insufficient:
                # invalid dates must fail before the output stage is created.
                with self.assertRaisesRegex(PublicationError, "invalid M1 observation/retrieval date"):
                    self.stage(manifest_pin=sha(raw))
                self.assertFalse(self.dest.exists())
                self.assertEqual(inventory(self.m0), original_m0)

    def test_retrieval_at_first_utc_midnight_after_observation_is_valid(self):
        raw = canonical(m1_manifest(retrieved="2026-10-26T00:00:00Z"))
        (self.candidate / "release-manifest.json").write_bytes(raw)
        result = self.stage(manifest_pin=sha(raw))
        self.assertEqual(result["status"], "STAGED_NOT_DEPLOYED")

    def test_monotonic_m1_refresh_preserves_m0_and_rejects_rollback(self):
        self.stage()
        prior = self.dest
        nextdir = self.base / "new-candidate"
        new_pin, new_manifest_pin = write_m1(nextdir, end="2026-11-01",
                                             retrieved="2026-11-04T15:33:50Z",
                                             c="d" * 64, suffix=b" updated")
        output = self.base / "future-tree"
        result = stage_overlay(prior, nextdir, output, new_pin, new_manifest_pin)
        self.assertIn("NEWER_CANDIDATE", result["decision"])
        self.assertEqual((output / "index.html").read_bytes(),
                         (self.m0 / "index.html").read_bytes())
        self.assertEqual((output / "m1/index.html").read_bytes(),
                         (nextdir / "index.html").read_bytes())
        with self.assertRaisesRegex(PublicationError, "rollback"):
            stage_overlay(output, self.candidate, self.base / "rollback", self.pin,
                          self.manifest_pin)
        with self.assertRaisesRegex(PublicationError, "unchanged"):
            stage_overlay(output, nextdir, self.base / "duplicate", new_pin,
                          new_manifest_pin)
        self.assertEqual((prior / "m1/index.html").read_bytes(),
                         (self.candidate / "index.html").read_bytes())

    def test_reviewed_identity_page_survives_newer_m1_refresh_byte_for_byte(self):
        """Synthetic stand-in for the PR #153 Git-blob-pinned public HTML."""
        self.stage()
        supplement_path = self.dest / "m1/identity-20261105.html"
        data = b"<html><body>synthetic reviewed identity evidence</body></html>"
        supplement_path.write_bytes(data)
        baseline = inventory(self.dest)
        nextdir = self.base / "refresh"
        new_pin, new_manifest_pin = write_m1(
            nextdir, end="2026-11-01",
            retrieved="2026-11-04T15:33:50Z", c="d" * 64,
            suffix=b" refreshed")
        output_dir = self.base / "preserved-refresh"
        with patch.dict(APPROVED_M1_SUPPLEMENT_BLOBS, {
            "identity-20261105.html": frozenset({git_blob_sha1(data)})
        }, clear=True):
            result = stage_overlay(self.dest, nextdir, output_dir,
                                   new_pin, new_manifest_pin)
        output = inventory(output_dir)
        self.assertEqual(result["m1_supplements_preserved"], 1)
        self.assertEqual(output["m1/identity-20261105.html"], data)
        self.assertEqual(output["m1/index.html"],
                         (nextdir / "index.html").read_bytes())
        self.assertEqual(output["m1/release-manifest.json"],
                         (nextdir / "release-manifest.json").read_bytes())
        self.assertEqual({k: v for k, v in output.items()
                          if not k.startswith("m1/")},
                         {k: v for k, v in baseline.items()
                          if not k.startswith("m1/")})
        self.assertEqual(inventory(self.dest), baseline)
        with patch.dict(APPROVED_M1_SUPPLEMENT_BLOBS, {
            "identity-20261105.html": frozenset({git_blob_sha1(data)})
        }, clear=True):
            with self.assertRaisesRegex(PublicationError, "rollback"):
                stage_overlay(output_dir, self.candidate,
                              self.base / "supplement-rollback",
                              self.pin, self.manifest_pin)
        self.assertFalse((self.base / "supplement-rollback").exists())

    def test_modified_reviewed_identity_or_extra_m1_member_fails_closed(self):
        self.stage()
        supplement_path = self.dest / "m1/identity-20261105.html"
        reviewed = b"synthetic approved identity HTML"
        supplement_path.write_bytes(reviewed)
        later = self.base / "later-with-supplement"
        pin, manifest_pin = write_m1(
            later, end="2026-11-01",
            retrieved="2026-11-04T15:33:50Z", c="d" * 64)
        target = self.base / "rejected-extra"
        with patch.dict(APPROVED_M1_SUPPLEMENT_BLOBS, {
            "identity-20261105.html": frozenset({git_blob_sha1(reviewed)})
        }, clear=True):
            supplement_path.write_bytes(reviewed + b"tampered")
            with self.assertRaisesRegex(PublicationError, "supplement digest mismatch"):
                stage_overlay(self.dest, later, target, pin, manifest_pin)
            self.assertFalse(target.exists())
            supplement_path.write_bytes(reviewed)
            unexpected = self.dest / "m1/unreviewed.html"
            unexpected.write_bytes(b"unreviewed")
            with self.assertRaisesRegex(PublicationError, "unapproved M1 supplemental inventory"):
                stage_overlay(self.dest, later, target, pin, manifest_pin)
            self.assertFalse(target.exists())
            unexpected.unlink()
            (later / "unreviewed.html").write_bytes(b"no extras in new candidates")
            with self.assertRaisesRegex(PublicationError, "unexpected M1 candidate inventory"):
                stage_overlay(self.dest, later, target, pin, manifest_pin)
            self.assertFalse(target.exists())

    def test_identity_pin_matches_separately_accepted_gh_pages_blob(self):
        self.assertEqual(APPROVED_M1_SUPPLEMENT_BLOBS, {
            "identity-20261105.html": frozenset({
                "5dfa72c6caa846365e0143267c0446309df90a17"})
        })

    def test_newer_reselected_seed_rejected_before_staging_and_preserves_previous_tree(self):
        self.stage()
        previous_bytes = inventory(self.dest)
        newer = self.base / "unreviewed-cohort"
        pin, manifest_pin = write_m1(newer, end="2026-11-01",
                                     retrieved="2026-11-04T15:33:50Z",
                                     c="d" * 64, seed="f" * 64,
                                     suffix=b" other cohort")
        rejected = self.base / "rejected-cohort"
        with self.assertRaisesRegex(PublicationError, "curated source seed changed"):
            stage_overlay(self.dest, newer, rejected, pin, manifest_pin)
        self.assertFalse(rejected.exists())
        self.assertEqual(inventory(self.dest), previous_bytes)

    def test_previous_m1_tampering_is_rejected(self):
        self.stage()
        (self.dest / "m1/index.html").write_bytes(b"changed")
        new_dir = self.base / "later"
        pin, receipt = write_m1(new_dir, end="2026-11-01",
                                retrieved="2026-11-04T15:33:50Z", c="d" * 64)
        with self.assertRaisesRegex(PublicationError, "HTML digest mismatch"):
            stage_overlay(self.dest, new_dir, self.base / "tampered-output", pin, receipt)


    def test_root_only_release_workflow_is_byte_pinned_without_dropping_older_pins(self):
        approved = APPROVED_RELEASE_METADATA_BLOBS[
            ".github/workflows/m1-release-candidate.yml"]
        self.assertIn("d09acd822e61d5ee4f5407f109409ecc7ec93e1f", approved)
        self.assertIn("a51e2fdfcba85c29e5a9d1c5c48608e484426294", approved)
        self.assertIn("36347a41f0947094363af0110d7d471288fb5c0a", approved)
        self.assertIn("a28ebaadf15a11049e522e0ea251aae94cc13a13", approved)
        self.assertIn("04754345ea279586924728e27b4eff7aafffe7fe", approved)
        self.assertIn("a8a2179d5867e6272134e4fcbb10a24ec3abb1af", approved)
        self.assertIn("6b384e147b8007f4d5563ce755117a45110c59b0", approved)
        self.assertIn("5a2a781a3eaeef2d1364d77ac9d893c342f2be6f", approved)
        self.assertIn("9367914e916c1e2c2323e4e0bfa2940860d1d0e1", approved)
        self.assertIn("4aba9ae0d51143ad668057077aa8672d1e087427", approved)
        self.assertIn("eb5a760838090f2a5cf89482a4bc85a400bcde6f", approved)
        self.assertIn("30a4eaa0e50f4343377f15fd4c9ad75f20c7600a", approved)
        self.assertEqual(len(approved), 29)
        self.assertIn("6fcc4b4b7a916590140058b9737acabe21ed3738", approved)
        self.assertIn("158404b40c3822e5202cc7b901513b7cd1163976", approved)
        self.assertIn("5c4fbb89640d6d3d226cb5caad3b80152e88917e", approved)
        self.assertIn("ffedf1808bc58fbfb33b5106918ba80301d1d528", approved)
        self.assertIn("4ac5defc7c0f13cd400bac2ec424688f7c01dd08", approved)
        self.assertIn("e91b22e13aea36dcade720ac677e7f826ecf7c52", approved)
        self.assertNotIn("0" * 40, approved)


    def test_newer_release_retains_byte_exact_prior_archive(self):
        self.stage()
        before = inventory(self.dest)
        newer = self.base / "new-source-gated-version"
        next_pin, next_manifest = write_m1(
            newer, end="2026-11-01", retrieved="2026-11-04T15:33:50Z",
            c="d" * 64, suffix=b" verified next")
        output = self.base / "archive-stage"
        result = stage_overlay(self.dest, newer, output, next_pin, next_manifest)
        archived_prefix = "m1/archives/" + self.pin + "/"
        emitted = inventory(output)
        self.assertEqual(result["m1_archived_releases_retained"], 1)
        for leaf in overlay.RELEASE_FILES:
            self.assertEqual(emitted[archived_prefix + leaf], before["m1/" + leaf])
        self.assertEqual(emitted["m1/index.html"], (newer / "index.html").read_bytes())
        self.assertEqual(emitted["m1/release-manifest.json"],
                         (newer / "release-manifest.json").read_bytes())
        for leaf in overlay.RELEASE_FILES:
            self.assertEqual(emitted[f"m1/archives/{next_pin}/{leaf}"],
                             emitted[f"m1/{leaf}"])
        self.assertEqual(inventory(self.dest), before)
        # Stable old page works from its own path with relative query links;
        # routing NEW links to this path is a separate user-visible slice.
        self.assertTrue((output / archived_prefix / "index.html").is_file())

    def test_successive_archive_replay_is_bounded_without_silent_eviction(self):
        self.assertEqual(overlay.MAX_RETAINED_M1_ARCHIVES, 6)
        self.stage()
        current = self.dest
        start = datetime(2026, 10, 25, tzinfo=timezone.utc).date()
        for i in range(1, overlay.MAX_RETAINED_M1_ARCHIVES + 1):
            candidate = self.base / f"candidate-{i}"
            pin, manifest = write_m1(
                candidate, end=(start + timedelta(days=i)).isoformat(),
                retrieved="2026-11-04T15:33:50Z",
                c=f"{i:064x}", suffix=f" snapshot-{i}".encode())
            destination = self.base / f"archive-{i}"
            prior = inventory(current)
            result = stage_overlay(current, candidate, destination, pin, manifest)
            emitted = inventory(destination)
            self.assertEqual(result["m1_archived_releases_retained"], i)
            self.assertEqual(inventory(current), prior)
            self.assertEqual(len(emitted), len(prior) + 3)
            for name, data in prior.items():
                if name.startswith("m1/archives/") or not name.startswith("m1/"):
                    self.assertEqual(emitted[name], data)
            for leaf in overlay.RELEASE_FILES:
                self.assertEqual(emitted[f"m1/archives/{pin}/{leaf}"],
                                 emitted[f"m1/{leaf}"])
            current = destination
        previous = inventory(current)
        i = overlay.MAX_RETAINED_M1_ARCHIVES + 1
        candidate = self.base / "overflow-candidate"
        pin, manifest = write_m1(
            candidate, end=(start + timedelta(days=i)).isoformat(),
            retrieved="2026-11-04T15:33:50Z",
            c=f"{i:064x}", suffix=b" over capacity")
        blocked = self.base / "retention-full"
        with self.assertRaisesRegex(PublicationError, "retention budget exhausted"):
            stage_overlay(current, candidate, blocked, pin, manifest)
        self.assertFalse(blocked.exists())
        self.assertEqual(inventory(current), previous)

    def test_retention_count_does_not_override_file_or_byte_budget(self):
        self.assertEqual(overlay.MAX_FILES, 100)
        self.assertEqual(overlay.MAX_FILE_BYTES, 8 * 1024 * 1024)
        self.assertEqual(overlay.MAX_TREE_BYTES, 24 * 1024 * 1024)
        self.stage()
        prior = inventory(self.dest)
        candidate = self.base / "budget-candidate"
        pin, manifest = write_m1(
            candidate, end="2026-11-01", retrieved="2026-11-04T15:33:50Z",
            c="d" * 64, suffix=b" larger snapshot")
        for field, cap in (
                ("MAX_FILES", len(prior) + 2),
                ("MAX_TREE_BYTES", max(sum(map(len, prior.values())),
                                       sum(map(len, inventory(candidate).values()))))):
            blocked = self.base / ("blocked-" + field)
            with self.subTest(field=field), patch.object(overlay, field, cap):
                with self.assertRaisesRegex(PublicationError, "overlay exceeds publication size/inventory budget"):
                    stage_overlay(self.dest, candidate, blocked, pin, manifest)
            self.assertFalse(blocked.exists())
            self.assertEqual(inventory(self.dest), prior)

    def test_corrupt_or_incomplete_archived_history_is_not_republished(self):
        self.stage()
        second = self.base / "second"
        pin, manifest = write_m1(second, end="2026-11-01",
                                 retrieved="2026-11-04T15:33:50Z",
                                 c="d" * 64, suffix=b" second")
        retained = self.base / "retained"
        stage_overlay(self.dest, second, retained, pin, manifest)
        third = self.base / "third"
        next_pin, next_manifest = write_m1(third, end="2026-11-02",
                                           retrieved="2026-11-05T15:33:50Z",
                                           c="e" * 64, suffix=b" third")
        old_html = retained / "m1/archives" / self.pin / "index.html"
        old_html.write_bytes(b"corrupted historical archive")
        blocked = self.base / "rejected-corruption"
        with self.assertRaisesRegex(PublicationError, "HTML digest mismatch"):
            stage_overlay(retained, third, blocked, next_pin, next_manifest)
        self.assertFalse(blocked.exists())
        old_html.write_bytes((self.candidate / "index.html").read_bytes())
        old_html.unlink()
        blocked = self.base / "rejected-incomplete"
        with self.assertRaisesRegex(PublicationError, "incomplete M1 archive"):
            stage_overlay(retained, third, blocked, next_pin, next_manifest)
        self.assertFalse(blocked.exists())

    def test_missing_or_tampered_current_alias_blocks_refresh(self):
        self.stage()
        next_source = self.base / "alias-next"
        next_pin, next_manifest = write_m1(
            next_source, end="2026-11-01", retrieved="2026-11-04T15:33:50Z",
            c="d" * 64, suffix=b" alias-next")
        alias = self.dest / "m1/archives" / self.pin / "index.html"
        original = alias.read_bytes()
        alias.write_bytes(b"tampered")
        with self.assertRaisesRegex(PublicationError, "HTML digest mismatch"):
            stage_overlay(self.dest, next_source, self.base / "alias-tampered",
                          next_pin, next_manifest)
        alias.write_bytes(original)
        alias.unlink()
        with self.assertRaisesRegex(PublicationError, "incomplete M1 archive"):
            stage_overlay(self.dest, next_source, self.base / "alias-missing",
                          next_pin, next_manifest)
        self.assertFalse((self.base / "alias-tampered").exists())
        self.assertFalse((self.base / "alias-missing").exists())

    def test_unknown_archive_paths_and_reused_candidate_digest_fail_closed(self):
        self.stage()
        upcoming = self.base / "reused-source"
        reused_pin, reused_manifest = write_m1(
            upcoming, end="2026-11-01",
            retrieved="2026-11-04T15:33:50Z", c=self.pin,
            suffix=b" changed content despite reused source digest")
        with self.assertRaisesRegex(PublicationError, "candidate digest reused"):
            stage_overlay(self.dest, upcoming, self.base / "reused-out",
                          reused_pin, reused_manifest)
        self.assertFalse((self.base / "reused-out").exists())
        foreign = self.dest / "m1/archives/unreviewed"
        foreign.mkdir(parents=True)
        (foreign / "index.html").write_bytes(b"not an accepted archive")
        other = self.base / "other-source"
        new_pin, new_manifest = write_m1(
            other, end="2026-11-01", retrieved="2026-11-04T15:33:50Z",
            c="d" * 64, suffix=b" different source")
        with self.assertRaisesRegex(PublicationError, "unrecognized M1 archive member"):
            stage_overlay(self.dest, other, self.base / "unrecognized-out",
                          new_pin, new_manifest)
        self.assertFalse((self.base / "unrecognized-out").exists())


if __name__ == "__main__":
    unittest.main()
