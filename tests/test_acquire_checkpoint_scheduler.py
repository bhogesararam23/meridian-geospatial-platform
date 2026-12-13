#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.checkpoint_scheduler import (  # noqa: E402
    plan_checkpoint_schedule,
)


class CheckpointSchedulerTest(unittest.TestCase):
    def test_skips_completed_and_assigns(self):
        plan = plan_checkpoint_schedule(
            tickets=[
                {"job_id": "a", "status": "pending", "kind": "extract",
                 "idempotency_key": "ka"},
                {"job_id": "b", "status": "succeeded", "kind": "extract",
                 "idempotency_key": "kb"},
            ],
            workers=[{"worker_id": "w1", "capabilities": ["extract"]}],
            completed_keys=[],
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["executed"])
        self.assertIsNone(plan["bus"])
        ids = {a["job_id"] for a in plan["schedule"]["assignments"]}
        self.assertIn("a", ids)
        self.assertNotIn("b", ids)


if __name__ == "__main__":
    unittest.main()
