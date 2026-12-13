#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.parallel_extract import plan_parallel_extract  # noqa: E402


class AcquireParallelExtractTest(unittest.TestCase):
    def test_slots(self):
        plan = plan_parallel_extract(
            members=[f"f{i}.bin" for i in range(10)],
            dataset_id="ds1",
            max_workers=3,
            batch_size=4,
        )
        self.assertFalse(plan["executed"])
        self.assertEqual(plan["member_count"], 10)  # 4*3=12 cap, 10 members
        self.assertEqual(len(plan["slots"]), 3)
        total = sum(len(s["jobs"]) for s in plan["slots"])
        self.assertEqual(total, plan["accepted_count"])


if __name__ == "__main__":
    unittest.main()
