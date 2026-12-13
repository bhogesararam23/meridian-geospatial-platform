#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.windowed_pipeline import plan_windowed_pipeline  # noqa: E402


class WindowedPipelineTest(unittest.TestCase):
    def test_composes_without_inventing(self):
        plan = plan_windowed_pipeline(
            asset_id="dem-1",
            west=8.0,
            south=47.0,
            east=9.0,
            north=48.0,
            width=1024,
            height=1024,
            source_crs="EPSG:4326",
            target_crs="EPSG:3857",
            change_pair={"before_id": "dem-1", "after_id": "dem-2"},
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["elevations_invented"])
        self.assertFalse(plan["product_activated"])
        self.assertIsNotNone(plan["reproject"])
        self.assertIsNotNone(plan["pyramid"])
        self.assertIsNotNone(plan["change_detect"])


if __name__ == "__main__":
    unittest.main()
