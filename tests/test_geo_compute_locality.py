#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute.locality import (  # noqa: E402
    plan_locality_assignments,
    worker_home_from_point,
)


class GeoComputeLocalityTest(unittest.TestCase):
    def test_prefer_home_regions(self):
        plan = plan_locality_assignments(
            region_ids=["6/33/21", "6/34/21", "6/40/40"],
            workers=[
                {"worker_id": "w-de", "home_regions": ["6/33/21", "6/34/21"]},
                {"worker_id": "w-other", "home_bbox": [100.0, 0.0, 110.0, 10.0]},
            ],
        )
        by = {a["region_id"]: a["worker_id"] for a in plan["assignments"]}
        self.assertEqual(by.get("6/33/21"), "w-de")
        self.assertEqual(by.get("6/34/21"), "w-de")
        self.assertIn("6/40/40", plan["unassigned"])

    def test_home_from_point(self):
        home = worker_home_from_point(
            worker_id="w1", lon=13.4, lat=52.5, base_zoom=6, pad_tiles=1)
        self.assertGreaterEqual(len(home["home_regions"]), 1)
        self.assertEqual(len(home["home_bbox"]), 4)


if __name__ == "__main__":
    unittest.main()
