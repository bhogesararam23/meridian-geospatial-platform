#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.incremental_rebuild import (  # noqa: E402
    plan_incremental_rebuild,
    summarize_rebuild_savings,
)


class TileIncrementalRebuildTest(unittest.TestCase):
    def test_rerun_subset(self):
        # Small DE-ish bbox at z=6 yields a few regions.
        prev = ["6/33/21", "6/33/22", "6/34/21", "6/34/22"]
        plan = plan_incremental_rebuild(
            base_zoom=6,
            min_zoom=4,
            max_zoom=8,
            west=8.0, south=48.0, east=9.5, north=49.5,
            previous_region_ids=prev,
            dirty_region_ids=["6/33/21", "6/99/99"],
            max_regions=64,
        )
        self.assertFalse(plan["executed"])
        self.assertGreaterEqual(plan["shards_rerun_count"], 1)
        self.assertTrue(plan["rerun_shared_coarse"])
        sav = summarize_rebuild_savings(plan)
        self.assertIsNotNone(sav["skip_ratio"])


if __name__ == "__main__":
    unittest.main()
