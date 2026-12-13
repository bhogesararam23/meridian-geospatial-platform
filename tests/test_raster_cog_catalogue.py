#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.cog_catalogue import inventory_cog_catalogue  # noqa: E402


class CogCatalogueTest(unittest.TestCase):
    def test_inventory(self):
        inv = inventory_cog_catalogue([
            {"asset_id": "dem1", "kind": "elevation", "path": "/x.tif",
             "crs": "EPSG:4326"},
            {"id": "bad"},
        ])
        self.assertEqual(inv["asset_count"], 1)
        self.assertEqual(inv["elevation_count"], 1)
        self.assertFalse(inv["pixels_invented"])
        self.assertTrue(inv["prefer_gdal"])


if __name__ == "__main__":
    unittest.main()
