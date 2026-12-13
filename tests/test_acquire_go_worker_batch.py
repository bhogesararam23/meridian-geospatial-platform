"""Python bridge for meridian-acquire worker batch (≥ 0.1.11)."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _bin() -> Path | None:
    for p in (
        ROOT / "native/go/meridian-acquire/meridian-acquire.exe",
        ROOT / "native/go/meridian-acquire/meridian-acquire",
    ):
        if p.is_file():
            return p
    return None


@unittest.skipUnless(_bin() is not None, "meridian-acquire binary not built")
class GoWorkerBatchTest(unittest.TestCase):
    def test_batch_has_blob(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_bin())
        from meridian.acquire import go_worker
        from meridian.archive.store import ArchiveStore

        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            put = store.put_stream(__import__("io").BytesIO(b"batch-payload"))
            sha = put["sha256"]
            tickets = [
                {
                    "ticket_version": 1,
                    "op": "has_blob",
                    "archive_root": str(store.root),
                    "expected_sha": sha,
                }
                for _ in range(4)
            ]
            results = go_worker.run_worker_batch(tickets, concurrency=2)
            self.assertEqual(len(results), 4)
            self.assertTrue(all(r.get("ok") and r.get("exists") for r in results))


if __name__ == "__main__":
    unittest.main()
