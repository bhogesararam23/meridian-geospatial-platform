#!/usr/bin/env python3
"""Windowed raster stats planner — no GDAL / no pixel I/O."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster import stats_plan as SP  # noqa: E402


class RasterStatsPlanTest(unittest.TestCase):
    def test_multi_band_jobs(self):
        plan = SP.build_stats_plan(
            -75.5, 38.5, -75.0, 39.0,
            tile_deg=0.25,
            bands=(1, 2),
            metrics=("min", "max"),
        )
        self.assertTrue(plan["ok"])
        self.assertEqual(plan["window_count"] * 2, plan["job_count"])
        bands = {j["band"] for j in plan["jobs"]}
        self.assertEqual(bands, {1, 2})
        self.assertEqual(plan["jobs"][0]["metrics"], ["min", "max"])
        stamped = SP.stamp_paths(plan, "/tmp/demo.tif")
        self.assertTrue(stamped["ok"])
        self.assertEqual(stamped["jobs"][0]["path"], "/tmp/demo.tif")
        summary = SP.summarize_plan(plan)
        self.assertEqual(summary["job_count"], plan["job_count"])

    def test_rejects_empty_bands(self):
        plan = SP.build_stats_plan(0, 0, 1, 1, bands=())
        self.assertFalse(plan["ok"])


if __name__ == "__main__":
    unittest.main()
