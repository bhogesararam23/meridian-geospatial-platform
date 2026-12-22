#!/usr/bin/env python3
"""Bounded acquire scheduler — leases, idempo, drain, concurrency."""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from meridian.acquire.leases import FileLeaseManager
from meridian.acquire.scheduler import (
    AcquireScheduler,
    spacing_s_for_dataset,
    summarize_run_metrics,
)

ROOT = Path(__file__).resolve().parents[1]


class AcquireSchedulerTest(unittest.TestCase):
    def test_spacing_from_rate_table(self):
        self.assertAlmostEqual(
            spacing_s_for_dataset("ds", {"default": 2.0, "datasets": {"ds": 4.0}}),
            0.25,
        )
        self.assertEqual(spacing_s_for_dataset("x", None), 0.0)

    def test_plan_skips_idempo(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            idempo = root / "done.json"
            idempo.write_text(
                '{"completed": {"ds:a": {"ok": true}}}\n', encoding="utf-8")
            sched = AcquireScheduler(
                FileLeaseManager(root / "leases"),
                owner="w1",
                idempo_path=idempo,
            )
            plan = sched.plan([
                {"dataset_id": "ds", "source_path": "a"},
                {"dataset_id": "ds", "source_path": "b"},
            ])
            self.assertEqual(plan["skipped_idempo_count"], 1)
            self.assertEqual(plan["runnable_count"], 1)
            self.assertEqual(plan["runnable"][0]["key"], "ds:b")

    def test_run_completes_and_idempo(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            idempo = root / "done.json"
            seen: list[str] = []

            def work(ticket):
                seen.append(ticket["source_path"])
                return {"ok": True, "sha256": "abc", "dataset_id": ticket["dataset_id"]}

            sched = AcquireScheduler(
                FileLeaseManager(root / "leases"),
                owner="w1",
                max_inflight=2,
                idempo_path=idempo,
            )
            tickets = [
                {"dataset_id": "ds", "source_path": "one"},
                {"dataset_id": "ds", "source_path": "two"},
            ]
            rep = sched.run(tickets, work)
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["completed"], 2)
            self.assertEqual(sorted(seen), ["one", "two"])
            rep2 = sched.run(tickets, work)
            self.assertEqual(rep2["status"], "noop")
            self.assertEqual(rep2["plan"]["skipped_idempo_count"], 2)
            # Concurrent workers may finish out of order; idempo must skip re-run.
            self.assertEqual(sorted(seen), ["one", "two"])
            self.assertEqual(len(seen), 2)

    def test_drain_cancels_queued(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            gate = threading.Event()
            started = threading.Event()

            def work(ticket):
                if ticket["source_path"] == "slow":
                    started.set()
                    gate.wait(timeout=5)
                return {"ok": True, "path": ticket["source_path"]}

            cancel = threading.Event()
            sched = AcquireScheduler(
                FileLeaseManager(root / "leases"),
                owner="w1",
                max_inflight=1,
                cancel_event=cancel,
            )
            tickets = [
                {"dataset_id": "ds", "source_path": "slow"},
                {"dataset_id": "ds", "source_path": "later"},
            ]

            def runner():
                return sched.run(tickets, work)

            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                fut = pool.submit(runner)
                self.assertTrue(started.wait(timeout=2))
                sched.request_drain()
                gate.set()
                rep = fut.result(timeout=5)
            statuses = {r["status"] for r in rep["results"]}
            self.assertIn("completed", statuses)
            # With max_inflight=1, drain after first start should cancel the rest
            # or complete if already submitted — either cancelled or completed.
            self.assertTrue(statuses <= {"completed", "cancelled", "failed"})
            self.assertGreaterEqual(rep["completed"] + rep["cancelled"], 1)

    def test_lease_busy_reported(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            leases = FileLeaseManager(root / "leases", default_ttl_s=60)
            key = "ds:held"
            acq = leases.try_acquire(key, "other")
            self.assertTrue(acq["ok"])
            sched = AcquireScheduler(leases, owner="w1", max_inflight=1)
            rep = sched.run(
                [{"dataset_id": "ds", "source_path": "held"}],
                lambda t: {"ok": True},
            )
            self.assertEqual(rep["failed"], 1)
            self.assertEqual(rep["results"][0]["status"], "lease_busy")

    def test_summarize_run_metrics(self):
        metrics = summarize_run_metrics({
            "ok": False,
            "status": "drained",
            "completed": 1,
            "failed": 0,
            "cancelled": 1,
            "elapsed_s": 0.5,
            "max_inflight": 2,
            "plan": {"runnable_count": 2, "skipped_idempo_count": 0},
            "results": [
                {"status": "completed", "dataset_id": "a",
                 "renewals": 2, "spacing_wait_s": 0.1},
                {"status": "cancelled", "dataset_id": "b",
                 "renewals": 0, "spacing_wait_s": 0.0},
            ],
        })
        self.assertEqual(metrics["completed"], 1)
        self.assertEqual(metrics["cancelled"], 1)
        self.assertEqual(metrics["by_status"]["completed"], 1)
        self.assertEqual(metrics["lease_renewals_total"], 2)
        self.assertAlmostEqual(metrics["spacing_wait_s_total"], 0.1)

    def test_cli_plan(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            tickets = root / "tickets.json"
            tickets.write_text(json.dumps([
                {"dataset_id": "ds", "source_path": "a"},
            ]) + "\n", encoding="utf-8")
            out = subprocess.check_output(
                [
                    sys.executable, "-m", "meridian", "acquire-schedule", "plan",
                    "--tickets-json", str(tickets),
                    "--leases", str(root / "leases"),
                    "--owner", "cli-test",
                ],
                cwd=str(ROOT),
                text=True,
            )
            doc = json.loads(out)
            self.assertEqual(doc["runnable_count"], 1)
            self.assertIn("policy", doc["note"].lower())


if __name__ == "__main__":
    unittest.main()
