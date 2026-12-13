#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute.spatial_shard import (  # noqa: E402
    parent_region_id,
    plan_spatial_shards,
    summarize_shard_balance,
)


class SpatialShardPlanTest(unittest.TestCase):
    def test_parent_and_pack(self):
        self.assertEqual(parent_region_id("6/10/20"), "5/5/10")
        self.assertIsNone(parent_region_id("0/0/0"))
        plan = plan_spatial_shards(
            base_zoom=6,
            west=8.0, south=48.0, east=9.0, north=49.0,
            max_regions_per_shard=2,
            max_regions=64,
        )
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["h3_s2_replaced"])
        self.assertEqual(plan["index_scheme"], "xyz")
        self.assertGreaterEqual(plan["shard_count"], 1)
        self.assertLessEqual(
            max(s["region_count"] for s in plan["shards"]),
            2,
        )
        bal = summarize_shard_balance(plan)
        self.assertEqual(bal["total_regions"], plan["regions_in_shards"])


if __name__ == "__main__":
    unittest.main()
