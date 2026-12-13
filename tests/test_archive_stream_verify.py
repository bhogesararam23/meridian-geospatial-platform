#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.archive import stream_verify as SV  # noqa: E402


class ArchiveStreamVerifyTest(unittest.TestCase):
    def test_roundtrip_and_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "blob.bin"
            data = b"x" * 50_000
            p.write_bytes(data)
            expect = hashlib.sha256(data).hexdigest()
            digest, size = SV.sha256_path(p, chunk=4096)
            self.assertEqual(digest, expect)
            self.assertEqual(size, len(data))
            ok = SV.verify_path(p, expect, chunk=8192)
            self.assertTrue(ok["ok"])
            bad = SV.verify_path(p, "0" * 64)
            self.assertFalse(bad["ok"])

    def test_prefix_and_truncated(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "blob.bin"
            data = b"abcdefghij" * 1000
            p.write_bytes(data)
            prefix = data[:4096]
            expect = hashlib.sha256(prefix).hexdigest()
            ok = SV.verify_prefix(p, expect, length=4096, chunk=1024)
            self.assertTrue(ok["ok"])
            self.assertFalse(ok["truncated"])
            short = Path(td) / "short.bin"
            short.write_bytes(data[:100])
            trunc = SV.verify_prefix(short, expect, length=4096)
            self.assertFalse(trunc["ok"])
            self.assertTrue(trunc["truncated"])
            digest, n = SV.sha256_range(p, offset=10, length=50)
            self.assertEqual(n, 50)
            self.assertEqual(
                digest, hashlib.sha256(data[10:60]).hexdigest())

    def test_multipart_resume_status(self):
        with tempfile.TemporaryDirectory() as td:
            full = Path(td) / "full.bin"
            data = b"abcdefghij" * 500
            full.write_bytes(data)
            expect = hashlib.sha256(data).hexdigest()
            done = SV.multipart_resume_status(
                full, expected_size=len(data), expected_sha256=expect)
            self.assertTrue(done["complete"])
            self.assertTrue(done["ok"])
            self.assertFalse(done["resumeable"])

            part = Path(td) / "part.bin"
            part.write_bytes(data[:1200])
            prefix = hashlib.sha256(data[:1200]).hexdigest()
            mid = SV.multipart_resume_status(
                part, expected_size=len(data),
                prefix_sha256=prefix, prefix_length=1200)
            self.assertTrue(mid["truncated"])
            self.assertTrue(mid["resumeable"])
            self.assertEqual(mid["bytes_remaining"], len(data) - 1200)

            missing = SV.multipart_resume_status(
                Path(td) / "nope.bin", expected_size=100)
            self.assertFalse(missing["resumeable"])
            self.assertEqual(missing["reason"], "missing_file")


if __name__ == "__main__":
    unittest.main()
