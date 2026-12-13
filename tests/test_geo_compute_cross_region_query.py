#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute.cross_region_query import (  # noqa: E402
    plan_cross_region_query,
)


class CrossRegionQueryTest(unittest.TestCase):
    def test_point_and_aggregate(self):
        plan = plan_cross_region_query(
            base_zoom=8,
            lon=8.5,
            lat=47.5,
            region_results=[
                {"region_id": "8/1/1", "ok": True, "hit_count": 2},
                {"region_id": "8/1/2", "ok": True, "hit_count": 1},
            ],
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["global_in_ram"])
        self.assertFalse(plan["executed"])
        self.assertEqual(plan["selected_count"], 1)
        self.assertIsNotNone(plan["aggregate"])


if __name__ == "__main__":
    unittest.main()
