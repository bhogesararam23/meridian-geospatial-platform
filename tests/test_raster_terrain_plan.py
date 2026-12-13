#!/usr/bin/env python3
"""Terrain derivative window planner — no GDAL / no pixel I/O."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster import terrain_plan as TP  # noqa: E402


class RasterTerrainPlanTest(unittest.TestCase):
    def test_hillshade_jobs(self):
        plan = TP.build_terrain_plan(
            -75.5, 38.5, -75.0, 39.0,
            kind="hillshade", tile_deg=0.25,
        )
        self.assertTrue(plan["ok"])
        self.assertEqual(plan["derivative"], "hillshade")
        self.assertGreater(plan["job_count"], 0)
        self.assertEqual(plan["jobs"][0]["job_kind"], "terrain_window")
        stamped = TP.stamp_paths(plan, "/tmp/dem.tif")
        self.assertEqual(stamped["jobs"][0]["path"], "/tmp/dem.tif")

    def test_rejects_bad_kind(self):
        plan = TP.build_terrain_plan(0, 0, 1, 1, kind="contour")
        self.assertFalse(plan["ok"])

    def test_metadata_qc_gate(self):
        bad = {
            "width": 0, "height": 5, "crs": None,
            "bands": [{"band": 1, "scale": 0.0, "offset": 0}],
        }
        plan = TP.build_terrain_plan(
            0, 0, 1, 1, kind="slope",
            inspect_doc=bad, require_metadata_qc=True,
        )
        self.assertFalse(plan["ok"])
        self.assertEqual(plan["error"], "metadata_qc_failed")


if __name__ == "__main__":
    unittest.main()
