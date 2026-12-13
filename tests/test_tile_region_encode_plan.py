#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.region_encode_plan import (  # noqa: E402
    plan_regional_encode,
    summarize_makespan,
)


class RegionEncodePlanTest(unittest.TestCase):
    def test_plan_and_makespan(self):
        plan = plan_regional_encode(
            base_zoom=8, min_zoom=6, max_zoom=10,
            west=-75.8, south=38.4, east=-75.0, north=39.9,
        )
        self.assertTrue(plan["ok"])
        self.assertEqual(plan["shared_coarse_zooms"], [6, 7])
        self.assertGreater(plan["shard_count"], 0)
        self.assertEqual(plan["shards"][0]["zooms"], [8, 9, 10])
        self.assertEqual(plan["production_default"], "sequential")
        ms = summarize_makespan(
            plan, seconds_per_shard=10.0, coarse_seconds=5.0, workers=2,
        )
        self.assertTrue(ms["ok"])
        self.assertGreater(ms["sequential_s"], ms["parallel_s"])


if __name__ == "__main__":
    unittest.main()
