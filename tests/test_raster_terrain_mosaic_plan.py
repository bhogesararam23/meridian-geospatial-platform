#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.terrain_mosaic_plan import plan_terrain_mosaic  # noqa: E402


class TerrainMosaicPlanTest(unittest.TestCase):
    def test_plans_without_inventing(self):
        plan = plan_terrain_mosaic(
            assets=[
                {"asset_id": "dem1", "kind": "elevation", "path": "/d.tif"},
            ],
            west=8.0,
            south=47.0,
            east=9.0,
            north=48.0,
            tile_deg=0.5,
        )
        self.assertTrue(plan["ok"])
        self.assertEqual(plan["elevation_asset_count"], 1)
        self.assertFalse(plan["elevations_invented"])
        self.assertFalse(plan["executed"])


if __name__ == "__main__":
    unittest.main()
