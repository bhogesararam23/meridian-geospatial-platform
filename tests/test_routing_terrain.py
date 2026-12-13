#!/usr/bin/env python3
from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.routing import terrain  # noqa: E402


class TerrainCostTest(unittest.TestCase):
    def test_grade_and_multiplier(self):
        g = terrain.grade_from_elevations(100.0, 10.0, 20.0)
        self.assertTrue(math.isclose(g, 0.1))
        up = terrain.slope_multiplier(0.1, uphill_factor=3.0)
        self.assertTrue(math.isclose(up, 1.3))
        down = terrain.slope_multiplier(-0.1, downhill_factor=0.5)
        self.assertTrue(math.isclose(down, 1.05))

    def test_apply_and_coverage(self):
        costs = terrain.apply_terrain_multipliers(
            [10.0, 20.0], [1, 2], {1: 1.5}, default_multiplier=1.0)
        self.assertEqual(costs, [15.0, 20.0])
        cov = terrain.summarize_terrain_coverage([1, 2, 3], {1: 0.05})
        self.assertEqual(cov["with_terrain"], 1)
        self.assertEqual(cov["without_terrain"], 2)

    def test_multipliers_from_grades(self):
        m = terrain.multipliers_from_edge_grades(
            [10, 11], {10: 0.2}, uphill_factor=2.0)
        self.assertIn(10, m)
        self.assertNotIn(11, m)
        self.assertTrue(math.isclose(m[10], 1.4))

    def test_rejects_bad_inputs(self):
        with self.assertRaises(ValueError):
            terrain.grade_from_elevations(0.0, 0.0, 1.0)
        with self.assertRaises(ValueError):
            terrain.slope_multiplier(float("nan"))
        with self.assertRaises(ValueError):
            terrain.apply_terrain_multipliers([1.0], [1], {1: 0.0})


if __name__ == "__main__":
    unittest.main()
