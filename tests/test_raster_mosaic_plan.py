#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.mosaic_plan import (  # noqa: E402
    attach_path,
    build_mosaic_plan,
)


class RasterMosaicPlanTest(unittest.TestCase):
    def test_build_and_attach(self):
        plan = build_mosaic_plan(
            -75.6, 38.4, -75.0, 39.0, tile_deg=0.25)
        self.assertTrue(plan["ok"])
        self.assertEqual(plan["job_count"], 9)
        stamped = attach_path(plan, "/tmp/demo.tif")
        self.assertTrue(stamped["ok"])
        self.assertEqual(stamped["jobs"][0]["path"], "/tmp/demo.tif")
        self.assertEqual(stamped["jobs"][0]["band"], 1)

    def test_rejects_oversized(self):
        plan = build_mosaic_plan(
            -180, -90, 180, 90, tile_deg=0.1, max_windows=10)
        self.assertFalse(plan["ok"])
        self.assertEqual(plan["job_count"], 0)


if __name__ == "__main__":
    unittest.main()
