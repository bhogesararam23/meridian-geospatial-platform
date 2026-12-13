#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.hierarchical_plan import (  # noqa: E402
    plan_partitioned_route,
    summarize_hierarchy_levels,
)


class HierarchicalPlanTest(unittest.TestCase):
    def test_same_and_cross(self):
        parts = ["de-n", "de-s", "de-e"]
        same = plan_partitioned_route(
            source_region="de-n", target_region="de-n",
            partition_ids=parts,
        )
        self.assertTrue(same["same_region"])
        self.assertEqual(same["load_partitions"], ["de-n"])

        overlays = [
            {"region_a": "de-n", "region_b": "de-s", "overlay_id": "ov1",
             "digest": "abc"},
            {"region_a": "de-s", "region_b": "de-e", "overlay_id": "ov2"},
        ]
        cross = plan_partitioned_route(
            source_region="de-n", target_region="de-s",
            partition_ids=parts, border_overlays=overlays,
        )
        self.assertFalse(cross["same_region"])
        self.assertEqual(cross["overlay_count"], 1)
        self.assertEqual(cross["overlays"][0]["overlay_id"], "ov1")
        self.assertFalse(cross["algorithms"]["production_wired"])

    def test_levels(self):
        s = summarize_hierarchy_levels([
            {"id": "a", "level": 0},
            {"id": "b", "level": 1},
            {"id": "c", "level": 1},
        ])
        self.assertEqual(s["levels"]["1"], 2)


if __name__ == "__main__":
    unittest.main()
