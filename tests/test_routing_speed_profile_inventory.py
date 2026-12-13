#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.speed_profile_inventory import (  # noqa: E402
    inventory_speed_profiles,
)


class SpeedProfileInventoryTest(unittest.TestCase):
    def test_counts(self):
        edges = [
            {"maxspeed_kmh": 50, "road_class": "S1400"},
            {"maxspeed": "unknown"},
            {"road_class": "S1200"},
        ]
        inv = inventory_speed_profiles(edges)
        self.assertEqual(inv["edge_count"], 3)
        self.assertEqual(inv["numeric_speed_count"], 1)
        self.assertEqual(inv["fields"]["maxspeed"]["unknown"], 1)
        self.assertEqual(inv["fields"]["road_class"]["present"], 2)


if __name__ == "__main__":
    unittest.main()
