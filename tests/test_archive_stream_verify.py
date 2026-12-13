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


if __name__ == "__main__":
    unittest.main()
