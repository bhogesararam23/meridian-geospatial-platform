#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.access_inventory import (  # noqa: E402
    inventory_edge_access,
    soft_mode_readiness,
)


class AccessInventoryTest(unittest.TestCase):
    def test_unknown_not_present(self):
        edges = [
            {"access": "yes", "bicycle": "unknown", "foot": None},
            {"access": "yes", "bicycle": "yes", "foot": "yes"},
        ]
        inv = inventory_edge_access(edges)
        self.assertEqual(inv["fields"]["bicycle"]["unknown"], 1)
        self.assertEqual(inv["fields"]["bicycle"]["present"], 1)
        self.assertEqual(inv["fields"]["foot"]["missing"], 1)
        ready = soft_mode_readiness(inv)
        self.assertFalse(ready["production_ready"])
        self.assertEqual(ready["bicycle"]["present"], 1)


if __name__ == "__main__":
    unittest.main()
