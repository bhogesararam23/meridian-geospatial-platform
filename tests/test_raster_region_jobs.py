#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.region_jobs import (  # noqa: E402
    plan_region_raster_jobs,
    summarize_region_raster_plan,
)


class RasterRegionJobsTest(unittest.TestCase):
    def test_plan_delaware_ish(self):
        plan = plan_region_raster_jobs(
            base_zoom=8,
            west=-75.8, south=38.4, east=-75.0, north=39.9,
            tile_deg=0.5,
            max_windows_per_region=100,
        )
        self.assertTrue(plan["ok"])
        self.assertGreater(plan["region_count"], 0)
        self.assertGreater(plan["total_windows"], 0)
        self.assertFalse(plan["regions_truncated"])
        roll = summarize_region_raster_plan(plan)
        self.assertEqual(roll["total_windows"], plan["total_windows"])


if __name__ == "__main__":
    unittest.main()
