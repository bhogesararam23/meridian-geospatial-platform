#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.terrain_window_pipeline import (  # noqa: E402
    plan_terrain_window_pipeline,
)


class TerrainWindowPipelineTest(unittest.TestCase):
    def test_plan_all_kinds(self):
        out = plan_terrain_window_pipeline(
            west=-1.0, south=-1.0, east=1.0, north=1.0,
            tile_deg=1.0,
            max_windows=16,
        )
        self.assertFalse(out["executed"])
        self.assertFalse(out["dem_values_invented"])
        self.assertEqual(out["kinds"], ["hillshade", "slope", "aspect"])
        self.assertEqual(len(out["plans"]), 3)


if __name__ == "__main__":
    unittest.main()
