#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.distributed_compute import (  # noqa: E402
    plan_distributed_raster,
)


class RasterDistributedComputeTest(unittest.TestCase):
    def test_region_mosaic_and_terrain(self):
        mosaic = plan_distributed_raster(
            kind="region_mosaic",
            west=8.0, south=48.0, east=8.5, north=48.5,
            base_zoom=6,
            max_regions=32,
        )
        self.assertTrue(mosaic["ok"])
        self.assertFalse(mosaic["executed"])
        terrain = plan_distributed_raster(
            kind="terrain",
            west=8.0, south=48.0, east=8.5, north=48.5,
            terrain_kind="slope",
        )
        self.assertTrue(terrain["ok"])
        ndvi = plan_distributed_raster(
            kind="ndvi",
            west=8.0, south=48.0, east=8.5, north=48.5,
            red_band=1, nir_band=2,
        )
        self.assertTrue(ndvi["ok"])
        self.assertFalse(ndvi["inner"]["calibration_invented"])
        self.assertTrue(ndvi["inner"]["gdal_preferred"])


if __name__ == "__main__":
    unittest.main()
