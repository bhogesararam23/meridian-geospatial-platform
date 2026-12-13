#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.landmark_route_plan import plan_landmark_route  # noqa: E402


class LandmarkRoutePlanTest(unittest.TestCase):
    def test_no_invented_path(self):
        plan = plan_landmark_route(
            graph_id="g1",
            source_node="n1",
            target_node="n2",
            landmarks=[
                {"landmark_id": "L1", "node_id": "n9", "distances": {"n1": 1}},
            ],
        )
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["distances_invented"])
        self.assertFalse(plan["production_wired"])
        self.assertIsNone(plan["path"])
        self.assertEqual(plan["usable_landmark_count"], 1)


if __name__ == "__main__":
    unittest.main()
