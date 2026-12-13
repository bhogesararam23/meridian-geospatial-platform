#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.native_parallel_plan import (  # noqa: E402
    plan_parallel_batch,
    score_parallel_evidence,
)


class NativeParallelPlanTest(unittest.TestCase):
    def test_chunking(self):
        plan = plan_parallel_batch(
            ["ring_area", "point_in_ring", "tile_xy"],
            max_workers=2,
            chunk_size=2,
        )
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["simd_adopted"])
        self.assertEqual(plan["chunk_count"], 2)
        self.assertEqual(plan["scheduled_workers"], 2)
        self.assertFalse(score_parallel_evidence(plan, {})["complete"])


if __name__ == "__main__":
    unittest.main()
