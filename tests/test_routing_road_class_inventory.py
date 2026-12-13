#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.road_class_inventory import (  # noqa: E402
    inventory_road_classes,
)


class RoadClassInventoryTest(unittest.TestCase):
    def test_counts(self):
        inv = inventory_road_classes(
            graph_id="g1",
            edges=[
                {"edge_id": "e1", "highway": "primary"},
                {"edge_id": "e2", "road_class": "residential"},
                {"edge_id": "e3"},
            ],
        )
        self.assertEqual(inv["by_class"]["primary"], 1)
        self.assertEqual(inv["by_class"]["residential"], 1)
        self.assertEqual(inv["by_class"]["unknown"], 1)
        self.assertFalse(inv["speeds_invented"])
        self.assertFalse(inv["production_wired"])


if __name__ == "__main__":
    unittest.main()
