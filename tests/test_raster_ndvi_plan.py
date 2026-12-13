#!/usr/bin/env python3
"""NDVI window planner — no GDAL / no pixel I/O."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster import ndvi_plan as NP  # noqa: E402


class RasterNdviPlanTest(unittest.TestCase):
    def test_plan_jobs(self):
        plan = NP.build_ndvi_plan(
            -75.5, 38.5, -75.0, 39.0,
            red_band=1, nir_band=2, tile_deg=0.25,
        )
        self.assertTrue(plan["ok"])
        self.assertGreater(plan["job_count"], 0)
        self.assertEqual(plan["jobs"][0]["kind"], "ndvi_window")
        self.assertEqual(plan["jobs"][0]["red_band"], 1)
        stamped = NP.stamp_paths(plan, "/tmp/ms.tif")
        self.assertEqual(stamped["jobs"][0]["path"], "/tmp/ms.tif")

    def test_rejects_same_bands(self):
        plan = NP.build_ndvi_plan(0, 0, 1, 1, red_band=1, nir_band=1)
        self.assertFalse(plan["ok"])


if __name__ == "__main__":
    unittest.main()
