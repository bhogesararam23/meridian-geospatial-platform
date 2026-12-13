#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute.hierarchical_index import (  # noqa: E402
    child_region_ids,
    dirty_ancestors,
    plan_hierarchy,
)


class HierarchicalIndexTest(unittest.TestCase):
    def test_children_and_ancestors(self):
        kids = child_region_ids("5/10/20")
        self.assertEqual(len(kids), 4)
        self.assertIn("6/20/40", kids)
        plan = plan_hierarchy(["6/20/40", "6/21/40"], include_children=True)
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["h3_s2_replaced"])
        self.assertEqual(plan["node_count"], 2)
        anc = dirty_ancestors(["6/20/40"])
        self.assertIn("5/10/20", anc["ancestors"])
        self.assertIn("0/0/0", anc["ancestors"])


if __name__ == "__main__":
    unittest.main()
