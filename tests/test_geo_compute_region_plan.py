#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute import (  # noqa: E402
    assign_points_to_regions,
    plan_xyz_regions,
    region_balance,
)
from meridian.geo_compute.region_plan import lonlat_to_tile  # noqa: E402


class RegionPlanTest(unittest.TestCase):
    def test_plan_delaware_zoom(self):
        plan = plan_xyz_regions(
            base_zoom=8,
            west=-75.8, south=38.4, east=-75.0, north=39.9,
            max_regions=10_000,
        )
        self.assertTrue(plan["ok"])
        self.assertGreater(plan["region_count"], 0)
        self.assertFalse(plan["truncated"])
        rid = plan["regions"][0]["region_id"]
        self.assertTrue(rid.startswith("8/"))

    def test_truncation_cap(self):
        plan = plan_xyz_regions(
            base_zoom=6, west=-180, south=-85, east=180, north=85,
            max_regions=4,
        )
        self.assertTrue(plan["truncated"])
        self.assertEqual(plan["region_count"], 4)

    def test_assign_and_balance(self):
        pts = [
            {"lon": -75.5, "lat": 39.0},
            {"lon": -75.51, "lat": 39.01},
            {"lon": -120.0, "lat": 37.0},
            {"lon": "bad", "lat": 1},
        ]
        a = assign_points_to_regions(pts, base_zoom=6)
        self.assertEqual(a["assigned_count"], 3)
        self.assertEqual(a["skipped"], 1)
        self.assertGreaterEqual(a["region_count"], 2)
        bal = region_balance(a["assignments"])
        self.assertEqual(bal["total_items"], 3)

    def test_lonlat_to_tile_stable(self):
        z, x, y = lonlat_to_tile(0.0, 0.0, 1)
        self.assertEqual(z, 1)
        self.assertEqual((x, y), (1, 1))


if __name__ == "__main__":
    unittest.main()
