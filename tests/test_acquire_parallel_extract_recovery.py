#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.parallel_extract_recovery import (  # noqa: E402
    plan_parallel_extract_recovery,
)


class ParallelExtractRecoveryTest(unittest.TestCase):
    def test_plan(self):
        out = plan_parallel_extract_recovery(
            members=["a.bin", "b.bin"],
            dataset_id="ds-1",
            workers=[{"worker_id": "w1", "status": "alive", "capacity": 2}],
            stale_worker_ids=["w-old"],
        )
        self.assertFalse(out["executed"])
        self.assertFalse(out["owners_invented"])
        self.assertIsNone(out["bus"])
        self.assertIn("schedule", out)
        self.assertIn("recovery", out)


if __name__ == "__main__":
    unittest.main()
