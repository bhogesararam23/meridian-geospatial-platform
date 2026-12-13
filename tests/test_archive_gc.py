"""ArchiveStore.gc_unreferenced — reference-safe CAS garbage collection."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.archive.store import ArchiveStore  # noqa: E402


class ArchiveGcTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.store = ArchiveStore(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def _plant_orphan(self, payload: bytes = b"orphan-blob") -> str:
        import hashlib
        sha = hashlib.sha256(payload).hexdigest()
        path = self.store.blob_path(sha)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        # Age the file so min_age_s=0 is not required for all cases.
        old = time.time() - 7200
        os.utime(path, (old, old))
        return sha

    def test_dry_run_lists_unreferenced_without_delete(self):
        put = self.store.put_stream(__import__("io").BytesIO(b"kept"))
        orphan = self._plant_orphan()
        rep = self.store.gc_unreferenced(dry_run=True, min_age_s=0)
        self.assertTrue(rep["ok"])
        self.assertTrue(rep["dry_run"])
        shas = {c["sha256"] for c in rep["candidates"]}
        self.assertIn(orphan, shas)
        self.assertNotIn(put["sha256"], shas)
        self.assertTrue(self.store.blob_path(orphan).is_file())
        self.assertTrue(self.store.has(put["sha256"]))

    def test_execute_deletes_orphan_keeps_referenced(self):
        put = self.store.put_stream(__import__("io").BytesIO(b"kept-2"))
        orphan = self._plant_orphan(b"delete-me")
        rep = self.store.gc_unreferenced(dry_run=False, min_age_s=0)
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["deleted_count"], 1)
        self.assertIn(orphan, rep["deleted"])
        self.assertFalse(self.store.blob_path(orphan).is_file())
        self.assertTrue(self.store.has(put["sha256"]))

    def test_protect_and_grace_period(self):
        orphan = self._plant_orphan(b"protected")
        young = self._plant_orphan(b"young")
        # Make young recent
        path = self.store.blob_path(young)
        now = time.time()
        os.utime(path, (now, now))
        rep = self.store.gc_unreferenced(
            dry_run=False, min_age_s=3600.0, protect_sha256={orphan})
        self.assertIn(orphan, rep["protected_skipped"])
        self.assertIn(young, rep["too_young"])
        self.assertTrue(self.store.blob_path(orphan).is_file())
        self.assertTrue(self.store.blob_path(young).is_file())

    def test_gc_does_not_delete_blob_published_during_dry_run_window(self):
        """Simultaneous publication: new ledger entry must not be GC'd."""
        orphan = self._plant_orphan(b"old-orphan")
        # Dry-run snapshot would list the orphan; then a concurrent put
        # lands a new referenced blob. Execute GC must keep the put.
        dry = self.store.gc_unreferenced(dry_run=True, min_age_s=0)
        self.assertIn(orphan, {c["sha256"] for c in dry["candidates"]})
        put = self.store.put_stream(__import__("io").BytesIO(b"concurrent-put"))
        rep = self.store.gc_unreferenced(dry_run=False, min_age_s=0)
        self.assertTrue(self.store.has(put["sha256"]))
        self.assertNotIn(put["sha256"], rep.get("deleted") or [])
        self.assertFalse(self.store.blob_path(orphan).is_file())


if __name__ == "__main__":
    unittest.main()
