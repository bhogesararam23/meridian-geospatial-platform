#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.hierarchical_bakeoff import (  # noqa: E402
    inventory_bakeoff_candidates,
    score_hierarchical_bakeoff,
)


class HierarchicalBakeoffTest(unittest.TestCase):
    def test_winner_null_without_evidence(self):
        score = score_hierarchical_bakeoff(
            graph_id="g1",
            results=[
                {"algorithm": "dijkstra", "mean_ms": 10.0, "equal_cost": True},
                {"algorithm": "ch", "mean_ms": 2.0, "equal_cost": True},
            ],
        )
        self.assertIsNone(score["winner"])
        self.assertFalse(score["production_wired"])
        self.assertFalse(score["speedups_invented"])

    def test_winner_with_refs(self):
        score = score_hierarchical_bakeoff(
            graph_id="g1",
            results=[
                {"algorithm": "dijkstra", "mean_ms": 10.0, "equal_cost": True},
                {"algorithm": "alt", "mean_ms": 4.0, "equal_cost": True},
            ],
            evidence_refs=["bench://alt"],
        )
        self.assertEqual(score["winner"]["algorithm"], "alt")
        self.assertFalse(score["production_wired"])
        inv = inventory_bakeoff_candidates()
        self.assertIn("ch", inv["candidates"])


if __name__ == "__main__":
    unittest.main()
