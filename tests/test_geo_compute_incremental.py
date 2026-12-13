#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute.incremental import (  # noqa: E402
    fingerprint_region_inputs,
    plan_incremental,
)


class IncrementalPlanTest(unittest.TestCase):
    def test_dirty_ids(self):
        plan = plan_incremental(
            previous_region_ids=["8/1/1", "8/1/2", "8/2/2"],
            dirty_region_ids=["8/1/2", "8/9/9"],
        )
        self.assertEqual(plan["recompute"], ["8/1/2"])
        self.assertEqual(plan["growth"], ["8/9/9"])
        self.assertIn("8/1/1", plan["skip"])

    def test_bbox_expand(self):
        from meridian.geo_compute import regions_for_bbox
        bb = regions_for_bbox(
            base_zoom=8, west=-75.8, south=38.4, east=-75.0, north=39.9,
        )
        plan = plan_incremental(
            previous_region_ids=bb["region_ids"],
            change_bbox=[-75.6, 38.5, -75.4, 38.7],
            base_zoom=8,
        )
        self.assertGreater(plan["recompute_count"], 0)
        self.assertFalse(plan["change_bbox_truncated"])

    def test_fingerprint(self):
        fp = fingerprint_region_inputs(
            "8/1/1", {"features": "abc", "attrs": "def"})
        self.assertEqual(fp["input_count"], 2)
        self.assertEqual(fp["inputs"][0]["name"], "attrs")

    def test_include_ancestors(self):
        plan = plan_incremental(
            previous_region_ids=["6/20/40", "5/10/20", "0/0/0"],
            dirty_region_ids=["6/20/40"],
            include_ancestors=True,
        )
        self.assertTrue(plan["include_ancestors"])
        self.assertGreater(plan["ancestor_count"], 0)
        self.assertIn("5/10/20", plan["recompute"])


if __name__ == "__main__":
    unittest.main()
