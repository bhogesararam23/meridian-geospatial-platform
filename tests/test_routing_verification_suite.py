#!/usr/bin/env python3
"""Composed routing verification suite."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import disconnected_differential as DD  # noqa: E402
from meridian.routing import oneway_differential as OD  # noqa: E402
from meridian.routing import turn_differential as TD  # noqa: E402
from meridian.routing import verification_suite as VS  # noqa: E402


class RoutingVerificationSuiteTest(unittest.TestCase):
    def test_empty_plan(self):
        plan = VS.empty_plan()
        ids = {s["id"] for s in plan["suites"]}
        self.assertEqual(
            ids,
            {"turn", "oneway", "disconnected", "long_distance",
             "map_match", "alternatives"})
        self.assertIn("sparse_fixtures", plan)

    def test_compose(self):
        turn = [TD.compare_route_costs({"cost": 1}, {"cost": 2})]
        oneway = [OD.compare_route_costs({"cost": 1}, {"error": "x"})]
        disc = [DD.compare_expect_unreachable({"error": "no_path"})]
        mm = [{
            "matches": [
                {"edge_id": 1, "point": [0.0, 0.0], "distance_m": 1},
                {"edge_id": 2, "point": [0.01, 0.0], "distance_m": 1},
            ],
        }]
        alts = [{
            "best": {"cost": 10},
            "searches": 2,
            "alternatives": [
                {"stretch": 1.1, "shared_fraction": 0.4},
            ],
        }]
        rep = VS.compose(
            turn_rows=turn, oneway_rows=oneway, disconnected_rows=disc,
            map_match_results=mm, alternatives_results=alts)
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["section_count"], 5)
        self.assertEqual(rep["sections"]["disconnected"]["ok_count"], 1)
        self.assertEqual(rep["sections"]["map_match"]["result_count"], 1)
        self.assertGreaterEqual(
            rep["sections"]["map_match"]["snap_path_jump_total"], 1)
        self.assertEqual(rep["sections"]["alternatives"]["alternative_total"], 1)


if __name__ == "__main__":
    unittest.main()
