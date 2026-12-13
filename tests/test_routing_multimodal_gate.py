#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.multimodal_gate import evaluate_multimodal_gate  # noqa: E402


class MultimodalGateTest(unittest.TestCase):
    def test_never_production_ready(self):
        edges = [
            {"access": "yes", "bicycle": "yes", "foot": "yes"},
            {"access": "yes", "bicycle": "yes", "foot": "yes"},
        ]
        gate = evaluate_multimodal_gate(
            edges, min_soft_fraction=0.0, rights_review_complete=True)
        self.assertTrue(gate["ok"])
        self.assertFalse(gate["production_ready"])
        self.assertFalse(gate["any_production_ready"])
        self.assertFalse(gate["transfers_invented"])
        self.assertFalse(gate["schedules_invented"])


if __name__ == "__main__":
    unittest.main()
