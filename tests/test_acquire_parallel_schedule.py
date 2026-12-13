#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.parallel_schedule import plan_parallel_schedule  # noqa: E402


class ParallelScheduleTest(unittest.TestCase):
    def test_assigns_extract_members(self):
        plan = plan_parallel_schedule(
            members=["a.tif", "b.tif", "c.tif"],
            dataset_id="ds1",
            workers=[
                {"worker_id": "w1", "capabilities": ["extract_member"]},
                {"worker_id": "w2", "capabilities": ["extract_member"]},
            ],
            max_workers=2,
            batch_size=10,
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["executed"])
        self.assertIsNone(plan["bus"])
        self.assertGreaterEqual(plan["assignment_count"], 1)


if __name__ == "__main__":
    unittest.main()
