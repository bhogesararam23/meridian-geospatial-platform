"""ArchiveStore.read_range + integrity_audit."""
from __future__ import annotations

import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.archive.store import ArchiveError, ArchiveStore  # noqa: E402


class ArchiveRangeAuditTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.store = ArchiveStore(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_read_range_partial(self):
        payload = b"abcdefghijklmnopqrstuvwxyz"
        put = self.store.put_stream(io.BytesIO(payload))
        sha = put["sha256"]
        mid = self.store.read_range(sha, offset=10, length=5)
        self.assertEqual(mid["data"], b"klmno")
        self.assertEqual(mid["length"], 5)
        self.assertFalse(mid["complete"])
        full = self.store.read_range(sha, offset=0)
        self.assertTrue(full["complete"])
        self.assertEqual(full["data"], payload)

    def test_read_range_beyond(self):
        put = self.store.put_stream(io.BytesIO(b"abc"))
        with self.assertRaises(ArchiveError):
            self.store.read_range(put["sha256"], offset=99)

    def test_integrity_audit_clean(self):
        self.store.put_stream(io.BytesIO(b"clean-blob"))
        rep = self.store.integrity_audit(sample_limit=8)
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["inventory"]["missing_count"], 0)
        self.assertTrue(rep["sample_verify"]["ok"])
        self.assertEqual(rep["incoming_staleness"]["stale_count"], 0)

    def test_integrity_audit_detects_orphan(self):
        import hashlib
        import os
        import time
        self.store.put_stream(io.BytesIO(b"kept"))
        orphan = hashlib.sha256(b"orphan").hexdigest()
        path = self.store.blob_path(orphan)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"orphan")
        old = time.time() - 7200
        os.utime(path, (old, old))
        rep = self.store.integrity_audit(sample_limit=8)
        self.assertIn(orphan, rep["inventory"]["unreferenced"])


if __name__ == "__main__":
    unittest.main()
