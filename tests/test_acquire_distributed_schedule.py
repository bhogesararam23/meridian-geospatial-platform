#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.distributed_schedule import (  # noqa: E402
    plan_distributed_schedule,
)


class DistributedScheduleTest(unittest.TestCase):
    def test_capability_affinity_and_idempotency(self):
        plan = plan_distributed_schedule(
            tickets=[
                {"job_id": "j1", "kind": "extract", "idempotency_key": "k1"},
                {"job_id": "j2", "kind": "extract", "idempotency_key": "k2"},
                {"job_id": "j3", "kind": "tile", "idempotency_key": "k3"},
            ],
            workers=[
                {"worker_id": "w-extract", "capabilities": ["extract"]},
                {"worker_id": "w-tile", "capabilities": ["tile"]},
            ],
            completed_keys=["k2"],
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["executed"])
        self.assertIsNone(plan["bus"])
        ids = {a["job_id"]: a["worker_id"] for a in plan["assignments"]}
        self.assertNotIn("j2", ids)
        self.assertEqual(ids["j1"], "w-extract")
        self.assertEqual(ids["j3"], "w-tile")

    def test_no_healthy_workers(self):
        plan = plan_distributed_schedule(
            tickets=[{"job_id": "j1", "kind": "extract"}],
            workers=[{"worker_id": "w1", "draining": True}],
        )
        self.assertFalse(plan["ok"])
        self.assertEqual(plan["reason"], "no_healthy_workers")


if __name__ == "__main__":
    unittest.main()
