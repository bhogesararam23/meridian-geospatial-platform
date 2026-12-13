#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.temporal_catalogue import (  # noqa: E402
    inventory_temporal_assets,
    plan_temporal_pairs,
)


class RasterTemporalCatalogueTest(unittest.TestCase):
    def test_inventory_and_pairs(self):
        inv = inventory_temporal_assets([
            {"asset_id": "a2", "acquired_at": "2024-06-01",
             "licence_domain": "open"},
            {"asset_id": "a1", "acquired_at": "2024-01-01",
             "licence_domain": "open"},
            {"asset_id": "bad"},
        ])
        self.assertFalse(inv["times_invented"])
        self.assertEqual(inv["asset_count"], 2)
        self.assertEqual(inv["assets"][0]["asset_id"], "a1")
        pairs = plan_temporal_pairs(inv)
        self.assertEqual(pairs["pair_count"], 1)
        self.assertFalse(pairs["executed"])
        self.assertTrue(pairs["pairs"][0]["product_publishable"])


if __name__ == "__main__":
    unittest.main()
