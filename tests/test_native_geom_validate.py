#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.native_geom_validate import plan_geometry_validation  # noqa: E402


class NativeGeomValidateTest(unittest.TestCase):
    def test_plans_without_inventing_validity(self):
        plan = plan_geometry_validation(
            geometries=[
                {"geom_id": "r1", "ring": [[0, 0], [1, 0], [1, 1], [0, 0]]},
                {"id": "missing"},
            ],
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["validity_invented"])
        self.assertTrue(plan["validate_ring_available"])
        self.assertEqual(plan["job_count"], 1)
        self.assertIsNone(plan["jobs"][0]["valid"])
        self.assertEqual(plan["jobs"][0]["coord_count"], 4)


if __name__ == "__main__":
    unittest.main()
