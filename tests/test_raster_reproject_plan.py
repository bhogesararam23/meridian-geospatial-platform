#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.reproject_plan import plan_reproject  # noqa: E402


class RasterReprojectPlanTest(unittest.TestCase):
    def test_plan(self):
        plan = plan_reproject(
            asset_id="dem1",
            source_crs="EPSG:4326",
            target_crs="EPSG:3857",
            west=8.0, south=48.0, east=8.5, north=48.5,
            resampling="bilinear",
            tile_deg=0.25,
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["executed"])
        self.assertGreaterEqual(plan["job_count"], 1)
        self.assertEqual(plan["jobs"][0]["kind"], "reproject_window")

    def test_same_crs_rejected(self):
        with self.assertRaises(ValueError):
            plan_reproject(
                asset_id="x",
                source_crs="EPSG:4326",
                target_crs="EPSG:4326",
                west=0, south=0, east=1, north=1,
            )


if __name__ == "__main__":
    unittest.main()
