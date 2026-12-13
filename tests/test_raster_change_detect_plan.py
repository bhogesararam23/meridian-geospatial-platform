#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.change_detect_plan import (  # noqa: E402
    plan_change_detection,
    summarize_change_plan,
)


class RasterChangeDetectPlanTest(unittest.TestCase):
    def test_plan_windows(self):
        plan = plan_change_detection(
            baseline_asset_id="dem-2020",
            compare_asset_id="dem-2024",
            west=8.0, south=48.0, east=8.5, north=48.5,
            method="abs_diff",
            tile_deg=0.25,
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["executed"])
        self.assertGreaterEqual(plan["job_count"], 1)
        self.assertEqual(plan["jobs"][0]["kind"], "change_detect_window")
        roll = summarize_change_plan(plan)
        self.assertEqual(roll["job_count"], plan["job_count"])

    def test_threshold_requires_value(self):
        with self.assertRaises(ValueError):
            plan_change_detection(
                baseline_asset_id="a",
                compare_asset_id="b",
                west=0, south=0, east=1, north=1,
                method="threshold_mask",
            )


if __name__ == "__main__":
    unittest.main()
