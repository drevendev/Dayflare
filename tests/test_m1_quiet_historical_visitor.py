"""Fail-closed controls for hosted copy preparation; real replay in browser CI."""
from hashlib import sha256
import unittest
from unittest.mock import patch
from tools import m1_quiet_historical_visitor as visitor


class QuietHistoricalVisitorTests(unittest.TestCase):
    def test_reject_unpinned_preview(self):
        for raw in (b"", b"x" * 9757, b"x" * 9758):
            with self.subTest(length=len(raw)), self.assertRaisesRegex(ValueError, "preview mismatch"):
                visitor.prepare(raw)

    def test_copy_marker_guard(self):
        # Artificial input admitted only to exercise the second validation layer.
        for raw in (b"x" * 9757,):
            with patch.object(visitor, "PREVIEW_SHA", sha256(raw).hexdigest()):
                with self.assertRaisesRegex(ValueError, "copy marker"):
                    visitor.prepare(raw)

    def test_output_pin_guard(self):
        text = "\n".join(old for old, _ in visitor.COPY).encode("utf-8")
        raw = text + b"x" * (9757 - len(text))
        with patch.object(visitor, "PREVIEW_SHA", sha256(raw).hexdigest()):
            with self.assertRaisesRegex(ValueError, "candidate mismatch"):
                visitor.prepare(raw)
