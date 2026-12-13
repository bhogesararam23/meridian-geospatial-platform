#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.routing import multimodal as mm  # noqa: E402


class MultimodalHelpersTest(unittest.TestCase):
    def test_coverage_and_gap(self):
        edges = [
            {"access_vehicle": "yes", "access_bicycle": "yes",
             "access_foot": "yes"},
            {"access_vehicle": "yes", "access_bicycle": "no",
             "access_foot": "yes"},
            {"access_vehicle": "yes", "access_bicycle": "unknown",
             "access_foot": "no"},
        ]
        cov = mm.profile_edge_coverage(edges)
        self.assertEqual(cov["traversable"]["car"], 3)
        self.assertEqual(cov["traversable"]["bicycle"], 2)
        self.assertEqual(cov["traversable"]["pedestrian"], 2)
        gap = mm.soft_mode_gap(cov)
        self.assertTrue(gap["soft_modes_ready"])
        self.assertAlmostEqual(gap["bicycle_vs_car"], 2 / 3)

    def test_transfer_penalties(self):
        self.assertEqual(mm.transfer_penalty_s("car", "car"), 0.0)
        self.assertEqual(mm.transfer_penalty_s("pedestrian", "car"), 120.0)
        self.assertEqual(mm.transfer_penalty_s("car", "bicycle"), 90.0)
        self.assertEqual(mm.transfer_penalty_s("bicycle", "pedestrian"), 30.0)


if __name__ == "__main__":
    unittest.main()
