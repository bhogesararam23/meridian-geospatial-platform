#!/usr/bin/env python3
"""Single-node multi-worker integration: registry + job_bridge + scheduler."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire import job_protocol as JP  # noqa: E402
from meridian.acquire.job_bridge import prepare_scheduler_batch  # noqa: E402
from meridian.acquire.leases import FileLeaseManager  # noqa: E402
from meridian.acquire.scheduler import AcquireScheduler  # noqa: E402
from meridian.acquire.worker_registry import WorkerRegistry  # noqa: E402


class MultiWorkerIntegrationTest(unittest.TestCase):
    def test_two_workers_registry_and_scheduler(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            reg = WorkerRegistry(td / "registry", default_ttl_s=30.0)
            reg.register("w-a", capabilities=["fetch"])
            reg.register("w-b", capabilities=["hash"])
            self.assertEqual(reg.list_workers()["live_count"], 2)

            jobs = [
                JP.new_ticket(
                    kind="fetch", dataset_id="geonames",
                    payload={"url": "file://a"}, job_id="j-a",
                    idempotency_key="idem-a"),
                JP.new_ticket(
                    kind="hash", dataset_id="geonames",
                    payload={"path": "x"}, job_id="j-b",
                    idempotency_key="idem-b"),
                JP.request_cancel(JP.new_ticket(kind="fetch", job_id="j-c")),
            ]
            batch = prepare_scheduler_batch(jobs)
            self.assertEqual(batch["ready_count"], 2)
            self.assertEqual(batch["refused_count"], 1)

            leases = FileLeaseManager(td / "leases", default_ttl_s=30.0)
            sched = AcquireScheduler(
                leases, owner="test-owner", max_inflight=2,
                idempo_path=td / "idempo.json",
            )
            tickets = [row["ticket"] for row in batch["ready"]]
            seen: list[str] = []

            def worker(t):
                seen.append(str(t.get("job_id")))
                return {"ok": True, "job_id": t.get("job_id")}

            result = sched.run(tickets, worker)
            self.assertTrue(result["ok"])
            self.assertEqual(result["completed"], 2)
            self.assertEqual(sorted(seen), ["j-a", "j-b"])

            # Idempotent re-run skips both.
            again = sched.run(tickets, worker)
            self.assertEqual(again["status"], "noop")
            self.assertEqual(again["plan"]["skipped_idempo_count"], 2)
            self.assertEqual(len(seen), 2)


if __name__ == "__main__":
    unittest.main()
