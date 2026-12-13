#!/usr/bin/env python3
"""One-way / directionality differential helpers."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import oneway_differential as OD  # noqa: E402


class OnewayDifferentialTest(unittest.TestCase):
    def test_effect_when_asserted_unreachable(self):
        rep = OD.compare_route_costs(
            {"distance_m": 100.0},
            {"error": "no_path"},
        )
        self.assertTrue(rep["directionality_effect_detected"])
        self.assertTrue(rep["asserted_unreachable"])
        self.assertEqual(rep["exploratory_cost"], 100.0)

    def test_delta_when_asserted_longer(self):
        rep = OD.compare_route_costs(
            {"cost": 10.0},
            {"cost": 15.0},
        )
        self.assertTrue(rep["directionality_effect_detected"])
        self.assertAlmostEqual(rep["delta"], 5.0)

    def test_summarize_batch(self):
        rows = [
            OD.compare_route_costs({"cost": 1}, {"cost": 2}),
            OD.compare_route_costs({"cost": 5}, {"error": "x"}),
            OD.compare_route_costs(None, None),
        ]
        s = OD.summarize_batch(rows)
        self.assertEqual(s["pairs"], 3)
        self.assertEqual(s["directionality_effect_count"], 2)
        self.assertEqual(s["asserted_unreachable_count"], 1)


if __name__ == "__main__":
    unittest.main()
