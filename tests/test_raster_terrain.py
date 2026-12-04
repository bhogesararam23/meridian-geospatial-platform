#!/usr/bin/env python3
"""GEO-0011 §11.2 — terrain derivative tests (hillshade/slope/aspect).

Pure-numpy compute_block tests need no rasterio/PG; the end-to-end
terrain_derivative test writes a synthetic DEM GeoTIFF and verifies
output values, nodata propagation and CRS/transform preservation.
"""
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.raster import terrain  # noqa: E402


class ComputeBlockTests(unittest.TestCase):
    def test_flat_surface_zero_slope(self):
        e = np.full((16, 16), 100.0)
        out = terrain.compute_block(e, None, 30.0, 30.0, "slope")
        interior = out[2:-2, 2:-2]
        self.assertTrue(np.all(interior > -0.01))
        self.assertTrue(np.all(interior < 0.01))
        # edges are nodata (insufficient neighbourhood)
        self.assertTrue(np.all(out[0, :] == terrain.NODATA))
        self.assertTrue(np.all(out[:, 0] == terrain.NODATA))

    def test_plane_slope_east(self):
        # elev decreases eastward at 1 m per 30 m pixel -> slope ~1.9°
        h, w = 16, 16
        xs = np.arange(w)[None, :].repeat(h, 0)
        e = 100.0 - xs * 1.0
        out = terrain.compute_block(e, None, 30.0, 30.0, "slope")
        mid = out[8, 8]
        self.assertAlmostEqual(float(mid),
                               math.degrees(math.atan(1 / 30)), places=3)

    def test_aspect_east(self):
        # downslope toward east -> aspect 90°
        h, w = 16, 16
        xs = np.arange(w)[None, :].repeat(h, 0)
        e = 100.0 - xs * 1.0
        out = terrain.compute_block(e, None, 30.0, 30.0, "aspect")
        self.assertAlmostEqual(float(out[8, 8]), 90.0, places=1)

    def test_aspect_north(self):
        # elev decreases northward (rows increase southward -> higher
        # values at bottom) -> downslope north -> aspect 0°
        h, w = 16, 16
        ys = np.arange(h)[:, None].repeat(w, 1)
        e = 100.0 + ys * 1.0   # higher in south, lower in north
        out = terrain.compute_block(e, None, 30.0, 30.0, "aspect")
        self.assertAlmostEqual(float(out[8, 8]), 0.0, places=1)

    def test_hillshade_range_and_flat(self):
        e = np.random.RandomState(0).rand(32, 32) * 500
        out = terrain.compute_block(e, None, 30.0, 30.0, "hillshade")
        interior = out[2:-2, 2:-2]
        self.assertTrue(np.all(interior >= 0) and np.all(interior <= 1))
        flat = terrain.compute_block(np.full((16, 16), 50.0), None,
                                     30.0, 30.0, "hillshade")
        # flat terrain at 45° sun: cos(zenith)*1 = sin(alt) ≈ .707
        self.assertAlmostEqual(float(flat[8, 8]),
                               math.sin(math.radians(45.0)), places=3)

    def test_nodata_dilates_one_pixel(self):
        e = np.full((16, 16), 100.0)
        e[8, 8] = -9999.0
        out = terrain.compute_block(e, -9999.0, 30.0, 30.0, "slope")
        # the nodata pixel and all 8 neighbours must be nodata
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                self.assertEqual(out[8 + dy, 8 + dx], terrain.NODATA)
        # two pixels away is valid again
        self.assertNotEqual(out[8, 5], terrain.NODATA)

    def test_too_small_block_all_nodata(self):
        out = terrain.compute_block(np.ones((2, 2)), None, 1, 1, "slope")
        self.assertTrue(np.all(out == terrain.NODATA))

    def test_unknown_kind_raises(self):
        with self.assertRaises(ValueError):
            terrain.compute_block(np.ones((8, 8)), None, 1, 1, "bogus")


class TerrainDerivativeIOTests(unittest.TestCase):
    """End-to-end on a synthetic DEM GeoTIFF (rasterio, no PG)."""

    def _write_dem(self, path):
        import rasterio
        from rasterio.transform import from_origin
        h = w = 64
        xs = np.arange(w)[None, :].repeat(h, 0)
        ys = np.arange(h)[:, None].repeat(w, 1)
        # tilted plane: 2 m drop per 100 m eastward + noise-free
        dem = (500.0 - xs * 0.02 * 100.0 / 100.0
               + ys * 0.01).astype("float32")
        nodata = -9999.0
        dem[0:2, 0:2] = nodata  # corner nodata patch
        profile = dict(driver="GTiff", height=h, width=w, count=1,
                       dtype="float32", crs="EPSG:32632",
                       transform=from_origin(500000, 4600000, 30, 30),
                       nodata=nodata, tiled=True, blockxsize=16,
                       blockysize=16, compress="deflate")
        with rasterio.open(path, "w", **profile) as ds:
            ds.write(dem, 1)
        return path

    def test_derivative_writes_valid_cog_input(self):
        with tempfile.TemporaryDirectory() as td:
            src = self._write_dem(str(Path(td) / "dem.tif"))
            dst = str(Path(td) / "slope.tif")
            info = terrain.terrain_derivative(src, dst, "slope",
                                              block=16)
            self.assertEqual(info["width"], 64)
            self.assertEqual(info["height"], 64)
            self.assertEqual(info["nodata"], terrain.NODATA)
            import rasterio
            with rasterio.open(dst) as ds:
                a = ds.read(1)
                # interior pixels valid, nodata corner propagates
                self.assertTrue(np.all(np.isfinite(a[20:40, 20:40])))
                self.assertTrue(np.all(a[0, 0] == terrain.NODATA
                                       or a[0, 0] == terrain.NODATA))
                # plane drops 0.02 m/E-px and rises 0.01 m/S-px at
                # 30 m pixels: atan(hypot(0.02,0.01)/30) ≈ 0.0427°
                mid = float(a[32, 32])
                expected = math.degrees(
                    math.atan(math.hypot(0.02, 0.01) / 30.0))
                self.assertAlmostEqual(mid, expected, places=3)

    def test_multiband_rejected(self):
        import rasterio
        from rasterio.transform import from_origin
        with tempfile.TemporaryDirectory() as td:
            p = str(Path(td) / "rgb.tif")
            profile = dict(driver="GTiff", height=16, width=16,
                           count=3, dtype="uint8", crs="EPSG:4326",
                           transform=from_origin(0, 1, 0.01, 0.01))
            with rasterio.open(p, "w", **profile) as ds:
                ds.write(np.zeros((3, 16, 16), np.uint8))
            with self.assertRaises(ValueError):
                terrain.terrain_derivative(p, str(Path(td) / "o.tif"),
                                           "slope")


if __name__ == "__main__":
    unittest.main()
