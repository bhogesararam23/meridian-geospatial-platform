#!/usr/bin/env python3
"""Geographic windowed COG read correctness (synthetic EPSG:4326 GeoTIFF)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster import cog  # noqa: E402


def _write_ramp_geotiff(path: Path) -> None:
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    # 4x4 grid: lon -75.04 .. -75.00, lat 39.00 .. 39.04 (0.01° cells)
    data = np.arange(16, dtype=np.float32).reshape(4, 4)
    transform = from_origin(-75.04, 39.04, 0.01, 0.01)
    with rasterio.open(
        path, "w", driver="GTiff", height=4, width=4, count=1,
        dtype="float32", crs="EPSG:4326", transform=transform,
        nodata=-9999.0,
    ) as ds:
        ds.write(data, 1)
        ds.update_tags(1, SCALE=1.0, OFFSET=0.0)


class CogWindowGeoTest(unittest.TestCase):
    def test_window_stats_covers_known_cell(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "ramp.tif"
            _write_ramp_geotiff(path)
            # Center of top-left cell ≈ value 0
            stats = cog.window_stats(
                str(path), -75.04, 39.03, -75.03, 39.04, out_size=8)
            self.assertTrue(stats.get("ok"))
            self.assertFalse(stats.get("empty"))
            self.assertEqual(stats["nodata"], -9999.0)
            # Window should be dominated by the 0 cell / neighbors
            self.assertLessEqual(stats["min"], 3.0)
            self.assertGreaterEqual(stats["max"], 0.0)

    def test_window_outside_extent_empty(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "ramp.tif"
            _write_ramp_geotiff(path)
            out = cog.window_for_bounds(
                str(path), -80.0, 30.0, -79.0, 31.0, out_size=4)
            self.assertTrue(out.get("empty"))


if __name__ == "__main__":
    unittest.main()
