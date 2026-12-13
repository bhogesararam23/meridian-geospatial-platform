#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.routing import soft_mode_inventory as inv  # noqa: E402


class SoftModeInventoryTest(unittest.TestCase):
    def test_counts_without_inventing(self):
        edges = [
            {"access_foot": "yes", "access_bicycle": "yes",
             "road_class": "S1400"},
            {"access_foot": "no", "sidewalk": "both"},  # explicit rare
        ]
        r = inv.inventory_edge_fields(edges)
        self.assertEqual(r["edge_count"], 2)
        self.assertEqual(r["known_fields"]["access_foot"], 2)
        self.assertEqual(r["absent_unless_sourced"]["sidewalk"], 1)
        self.assertEqual(r["absent_unless_sourced"]["cycleway"], 0)
        self.assertIn("evaluation_only", r["note"])


if __name__ == "__main__":
    unittest.main()
