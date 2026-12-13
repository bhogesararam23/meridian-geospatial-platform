#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.turn_differential import (  # noqa: E402
    compare_route_costs,
    summarize_batch,
)


class TurnDifferentialTest(unittest.TestCase):
    def test_cost_increase_detected(self):
        d = compare_route_costs({"cost": 100.0}, {"cost": 120.0})
        self.assertTrue(d["restriction_effect_detected"])
        self.assertAlmostEqual(d["delta"], 20.0)

    def test_restricted_unreachable(self):
        d = compare_route_costs({"cost": 50.0}, {"error": "unreachable"})
        self.assertTrue(d["restricted_unreachable"])
        self.assertTrue(d["restriction_effect_detected"])

    def test_batch_summary(self):
        rows = [
            compare_route_costs({"cost": 10}, {"cost": 10}),
            compare_route_costs({"cost": 10}, {"cost": 15}),
            compare_route_costs({"cost": 10}, {"error": "x"}),
        ]
        s = summarize_batch(rows)
        self.assertEqual(s["pairs"], 3)
        self.assertEqual(s["restriction_effect_count"], 2)
        self.assertEqual(s["restricted_unreachable_count"], 1)


if __name__ == "__main__":
    unittest.main()
