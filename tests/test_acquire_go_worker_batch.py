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

    def test_batch_drain_emits_draining_metrics(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_bin())
        from meridian.acquire import go_worker
        from meridian.archive.store import ArchiveStore

        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            put = store.put_stream(__import__("io").BytesIO(b"drain-payload"))
            tickets = [{
                "ticket_version": 1,
                "op": "has_blob",
                "archive_root": str(store.root),
                "expected_sha": put["sha256"],
            }]
            results = go_worker.run_worker_batch(
                tickets, concurrency=1, include_metrics=True,
                end_control="drain")
            self.assertTrue(any(r.get("ok") and r.get("exists") for r in results))
            self.assertTrue(any(r.get("draining") for r in results), results)

    def test_batch_skips_busy_lease(self):
        os.environ["MERIDIAN_ACQUIRE_BIN"] = str(_bin())
        from meridian.acquire import go_worker
        from meridian.acquire.leases import FileLeaseManager
        from meridian.archive.store import ArchiveStore

        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(Path(td) / "archive")
            put = store.put_stream(__import__("io").BytesIO(b"lease-payload"))
            sha = put["sha256"]
            lease_root = Path(td) / "leases"
            mgr = FileLeaseManager(lease_root)
            key = f"has-{sha}"
            self.assertTrue(mgr.try_acquire(key, "other-worker")["ok"])
            tickets = [{
                "ticket_version": 1,
                "op": "has_blob",
                "archive_root": str(store.root),
                "expected_sha": sha,
                "idempotency_key": key,
            }]
            results = go_worker.run_worker_batch(
                tickets, concurrency=1, lease_dir=lease_root, lease_owner="me",
            )
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].get("status"), "lease_busy")


class GoWorkerLeaseUnitTest(unittest.TestCase):
    def test_all_busy_returns_without_binary(self):
        """When every ticket is lease-busy, no binary invocation is required."""
        from meridian.acquire import go_worker
        from meridian.acquire.leases import FileLeaseManager

        with tempfile.TemporaryDirectory() as td:
            mgr = FileLeaseManager(td)
            mgr.try_acquire("k1", "holder")
            os.environ.pop("MERIDIAN_ACQUIRE_BIN", None)
            results = go_worker.run_worker_batch(
                [{"idempotency_key": "k1", "op": "noop"}],
                lease_dir=td,
                lease_owner="other",
            )
            self.assertEqual(results[0]["status"], "lease_busy")

    def test_end_control_rejects_unknown(self):
        from meridian.acquire import go_worker
        with self.assertRaises(ValueError):
            go_worker.run_worker_batch(
                [{"op": "noop"}], end_control="explode")


if __name__ == "__main__":
    unittest.main()
