#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.soft_mode_gate import evaluate_soft_mode_gate  # noqa: E402


class SoftModeGateTest(unittest.TestCase):
    def test_never_production_ready(self):
        edges = [
            {"bicycle": "yes", "foot": "yes", "maxspeed_kmh": 30},
            {"bicycle": "yes", "foot": "yes"},
        ]
        g = evaluate_soft_mode_gate(edges, min_present_fraction=0.5)
        self.assertTrue(g["bicycle"]["attribute_threshold_met"])
        self.assertTrue(g["pedestrian"]["attribute_threshold_met"])
        self.assertFalse(g["bicycle"]["production_ready"])
        self.assertFalse(g["any_production_ready"])


if __name__ == "__main__":
    unittest.main()
