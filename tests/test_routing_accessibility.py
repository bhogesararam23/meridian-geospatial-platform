"""Accessibility costing helpers — no invented standards."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.accessibility import (  # noqa: E402
    apply_edge_multipliers, summarize_accessibility_coverage,
)


class AccessibilityCostTest(unittest.TestCase):
    def test_multipliers(self):
        costs = apply_edge_multipliers(
            [10.0, 20.0, 30.0], [1, 2, 3], {2: 1.5},
        )
        self.assertEqual(costs, [10.0, 30.0, 30.0])

    def test_rejects_non_positive(self):
        with self.assertRaises(ValueError):
            apply_edge_multipliers([1.0], [1], {1: 0.0})

    def test_coverage_summary(self):
        s = summarize_accessibility_coverage([1, 2, 3], {1: 1.2})
        self.assertEqual(s["with_multiplier"], 1)
        self.assertAlmostEqual(s["coverage_fraction"], 1 / 3)


if __name__ == "__main__":
    unittest.main()
