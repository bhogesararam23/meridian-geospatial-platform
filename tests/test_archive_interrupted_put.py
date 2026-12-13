"""Interrupted CAS put leaves tmp leftovers visible to integrity_audit."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.archive.store import ArchiveStore  # noqa: E402


class InterruptedPutTest(unittest.TestCase):
    def test_tmp_leftover_flagged(self):
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(td)
            # Simulate crash mid-put: plant a .tmp- file under blobs/
            tmp = store.blobs / "ab" / ".tmp-crash-leftover"
            tmp.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_bytes(b"partial")
            inv = store.inventory()
            self.assertGreaterEqual(inv["tmp_leftover_count"], 1)
            audit = store.integrity_audit(sample_limit=4)
            self.assertFalse(audit["ok"])
            self.assertGreaterEqual(
                audit["inventory"]["tmp_leftover_count"], 1)
            self.assertIn("incoming_staleness", audit)
            self.assertGreaterEqual(
                audit["incoming_staleness"]["candidate_count"], 1)


if __name__ == "__main__":
    unittest.main()
