#!/usr/bin/env python3
"""Multi-worker integration: registry-shaped workers + distributed schedule."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.distributed_schedule import (  # noqa: E402
    plan_distributed_schedule,
)
from meridian.acquire.idempotency_store import (  # noqa: E402
    plan_append_completed,
)


class DistributedScheduleIntegrationTest(unittest.TestCase):
    def test_two_workers_round_trip_filter(self):
        workers = [
            {"worker_id": "w1", "capabilities": ["extract"], "region_id": "eu"},
            {"worker_id": "w2", "capabilities": ["tile"], "region_id": "us"},
        ]
        tickets = [
            {"job_id": "a", "kind": "extract", "idempotency_key": "ka",
             "dataset_id": "d1"},
            {"job_id": "b", "kind": "tile", "idempotency_key": "kb",
             "dataset_id": "d2"},
            {"job_id": "c", "kind": "extract", "idempotency_key": "kc",
             "dataset_id": "d1"},
        ]
        plan = plan_distributed_schedule(
            tickets=tickets,
            workers=workers,
            completed_keys=[],
            sources=[
                {"dataset_id": "d1", "max_inflight": 2},
                {"dataset_id": "d2", "max_inflight": 1},
            ],
        )
        self.assertTrue(plan["ok"])
        self.assertEqual(plan["assignment_count"], 3)
        self.assertIsNone(plan["bus"])
        # Simulate completion of one key then re-plan
        append = plan_append_completed(
            store_path="idempotency.json",
            new_keys=["kb"],
            existing=["ka"],
        )
        done = list(append.get("merged_keys") or [])
        plan2 = plan_distributed_schedule(
            tickets=tickets,
            workers=workers,
            completed_keys=done,
        )
        ids = {a["job_id"] for a in plan2["assignments"]}
        self.assertEqual(ids, {"c"})


if __name__ == "__main__":
    unittest.main()
