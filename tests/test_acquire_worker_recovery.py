#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.worker_recovery import plan_worker_recovery  # noqa: E402


class WorkerRecoveryTest(unittest.TestCase):
    def test_composes_without_bus(self):
        plan = plan_worker_recovery(
            tickets=[
                {
                    "job_id": "j1",
                    "status": "leased",
                    "lease_owner": "w-dead",
                    "lease_expires_at": 1.0,
                },
                {
                    "job_id": "j2",
                    "status": "dead_letter",
                    "attempt": 3,
                    "max_attempts": 3,
                    "last_error": "boom",
                },
            ],
            stale_worker_ids=["w-dead"],
            now=100.0,
            cancel_job_ids=["j1"],
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["executed"])
        self.assertIsNone(plan["bus"])
        self.assertFalse(plan["owners_invented"])
        self.assertGreaterEqual(
            len(plan["lease_recovery"].get("reclaim") or []), 1)


if __name__ == "__main__":
    unittest.main()
