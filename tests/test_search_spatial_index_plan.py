#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.spatial_index_plan import (  # noqa: E402
    inventory_spatial_indexes,
    plan_index_build,
)


class SearchSpatialIndexPlanTest(unittest.TestCase):
    def test_inventory_and_reject_h3(self):
        inv = inventory_spatial_indexes()
        self.assertEqual(inv["production_default"], "postgis_gist")
        self.assertFalse(inv["replace_xyz"])
        bad = plan_index_build(generation_id="g1", strategy_id="h3_cells")
        self.assertFalse(bad["ok"])
        ok = plan_index_build(
            generation_id="g1", strategy_id="postgis_gist",
            estimated_documents=1000)
        self.assertTrue(ok["ok"])
        self.assertFalse(ok["executed"])


if __name__ == "__main__":
    unittest.main()
