#!/usr/bin/env python3
"""COG window planning — no GDAL I/O, no PostGIS."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster import cog as rcog  # noqa: E402


class CogPlanWindowsTest(unittest.TestCase):
    def test_plan_windows_bounded(self):
        plan = rcog.plan_windows(
            -75.6, 38.4, -75.0, 39.0, tile_deg=0.25)
        self.assertTrue(plan["ok"])
        self.assertEqual(plan["nx"], 3)
        self.assertEqual(plan["ny"], 3)
        self.assertEqual(plan["count"], 9)
        self.assertEqual(plan["windows"][0]["west"], -75.6)

    def test_plan_windows_caps_global(self):
        bad = rcog.plan_windows(
            -180, -90, 180, 90, tile_deg=0.1, max_windows=100)
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["count"], 0)

    def test_plan_windows_rejects_inverted(self):
        bad = rcog.plan_windows(1.0, 0.0, 0.0, 1.0)
        self.assertFalse(bad["ok"])


if __name__ == "__main__":
    unittest.main()
