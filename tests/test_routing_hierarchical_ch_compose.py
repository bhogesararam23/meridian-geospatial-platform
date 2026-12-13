#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.hierarchical_ch_compose import (  # noqa: E402
    compose_hierarchical_ch,
)


class HierarchicalChComposeTest(unittest.TestCase):
    def test_compose_refuses(self):
        out = compose_hierarchical_ch(
            graph_id="g1",
            bakeoff_results=[
                {"algorithm": "dijkstra", "mean_ms": 100.0, "equal_cost": True},
                {"algorithm": "ch", "mean_ms": 40.0, "equal_cost": True},
            ],
        )
        self.assertFalse(out["production_wired"])
        self.assertFalse(out["publishable"])
        self.assertIn("bakeoff", out)
        self.assertIn("ch_gate", out)


if __name__ == "__main__":
    unittest.main()
