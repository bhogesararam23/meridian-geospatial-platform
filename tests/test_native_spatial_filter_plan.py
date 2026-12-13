#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.native_spatial_filter_plan import plan_spatial_filters  # noqa: E402


class NativeSpatialFilterPlanTest(unittest.TestCase):
    def test_plans_without_inventing_hits(self):
        plan = plan_spatial_filters(
            jobs=[
                {"job_id": "a", "op": "filter_radius", "lon": 0, "lat": 0,
                 "radius_m": 1000},
                {"job_id": "b", "op": "magic_filter"},
            ],
        )
        self.assertEqual(plan["job_count"], 1)
        self.assertEqual(plan["skipped_count"], 1)
        self.assertIsNone(plan["jobs"][0]["hits"])
        self.assertFalse(plan["hits_invented"])
        self.assertFalse(plan["simd_adopted"])


if __name__ == "__main__":
    unittest.main()
