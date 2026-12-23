"""GEO-0011 M9-K: spatial subsetting of PMTiles and COGs (no DB needed)."""
import gzip
import math
import tempfile
import unittest
from pathlib import Path

from meridian.region import subset


def lonlat_to_tile(lon, lat, z):
    n = 2 ** z
    x = int(math.floor((lon + 180) / 360 * n))
    r = math.radians(lat)
    y = int(math.floor((1 - math.log(math.tan(r) + 1 / math.cos(r))
                        / math.pi) / 2 * n))
    return min(max(x, 0), n - 1), min(max(y, 0), n - 1)


def make_pmtiles(path, zooms=(0, 1, 2, 3), matrix="webmerc"):
    from pmtiles.tile import (Compression, TileType, zxy_to_tileid)
    from pmtiles.writer import Writer
    tiles = []
    for z in zooms:
        for x in range(2 ** z):
            for y in range(2 ** z):
                tiles.append((zxy_to_tileid(z, x, y), z, x, y))
    tiles.sort()
    with open(path, "wb") as f:
        w = Writer(f)
        for tid, z, x, y in tiles:
            w.write_tile(tid, gzip.compress(f"{z}/{x}/{y}".encode(), mtime=0))
        w.finalize({
            "version": 3, "tile_compression": Compression.GZIP,
            "tile_type": TileType.MVT, "min_zoom": min(zooms),
            "max_zoom": max(zooms), "min_lon_e7": -1800000000,
            "min_lat_e7": -850511287, "max_lon_e7": 1800000000,
            "max_lat_e7": 850511287, "center_zoom": 0, "center_lon_e7": 0,
            "center_lat_e7": 0},
            {"name": "t", "format": "pbf", "type": "overlay",
             "meridian": {"matrix": matrix, "tile_count": len(tiles),
                          "zooms": list(zooms)}})
    return len(tiles)


class SubsetPmtilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.src = Path(self.tmp.name) / "src.pmtiles"
        self.n = make_pmtiles(self.src)

    def _read(self, path):
        from pmtiles.reader import Reader, MmapSource, all_tiles
        with open(path, "rb") as f:
            gb = MmapSource(f)
            rd = Reader(gb)
            out = {k: d for k, d in all_tiles(gb)}
            return rd.header(), rd.metadata(), out

    def test_keeps_exactly_the_tiles_covering_the_bounds(self):
        b = (5.9, 45.8, 10.5, 47.8)                   # Switzerland
        out = Path(self.tmp.name) / "ch.pmtiles"
        res = subset.subset_pmtiles(self.src, b, out)
        header, meta, tiles = self._read(out)
        want = set()
        for z in (0, 1, 2, 3):
            x0, y1 = lonlat_to_tile(b[0], b[1], z)    # SW corner
            x1, y0 = lonlat_to_tile(b[2], b[3], z)    # NE corner
            for x in range(x0, x1 + 1):
                for y in range(y0, y1 + 1):
                    want.add((z, x, y))
        self.assertEqual(set(tiles), want)
        self.assertLess(res["tile_count"], res["source_tile_count"])
        self.assertEqual(res["source_tile_count"], self.n)
        # tile bytes are copied verbatim
        for (z, x, y), data in tiles.items():
            self.assertEqual(gzip.decompress(data), f"{z}/{x}/{y}".encode())
        self.assertEqual(meta["meridian"]["tile_count"], len(tiles))
        self.assertEqual(meta["meridian"]["subset"]["source_tile_count"],
                         self.n)
        self.assertEqual(header["min_zoom"], 0)
        self.assertEqual(header["max_zoom"], 3)
        self.assertEqual(header["min_lon_e7"], int(5.9e7))
        self.assertEqual(res["sha256"], subset.sha256_file(out))

    def test_whole_world_keeps_everything(self):
        out = Path(self.tmp.name) / "w.pmtiles"
        res = subset.subset_pmtiles(self.src, (-180, -85, 180, 85), out)
        self.assertEqual(res["tile_count"], self.n)

    def test_no_intersection_and_bad_input_raise(self):
        out = Path(self.tmp.name) / "x.pmtiles"
        with self.assertRaises(ValueError):
            subset.subset_pmtiles(self.src, (10, 50, 5, 40), out)   # w>e
        # polar sliver outside the web-mercator world still maps to tiles,
        # so use a non-webmerc archive for the refusal case
        bad = Path(self.tmp.name) / "polar.pmtiles"
        make_pmtiles(bad, zooms=(0,), matrix="polar_north")
        with self.assertRaises(ValueError):
            subset.subset_pmtiles(bad, (0, 0, 10, 10), out)

    def test_subset_is_deterministic(self):
        a, b = (Path(self.tmp.name) / n for n in ("a.pmtiles", "b.pmtiles"))
        r1 = subset.subset_pmtiles(self.src, (5.9, 45.8, 10.5, 47.8), a)
        r2 = subset.subset_pmtiles(self.src, (5.9, 45.8, 10.5, 47.8), b)
        self.assertEqual(r1["sha256"], r2["sha256"])


class SubsetCogTest(unittest.TestCase):
    def setUp(self):
        import numpy as np
        import rasterio
        from rasterio.transform import from_origin
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.src = Path(self.tmp.name) / "src.tif"
        self.data = (np.arange(600 * 600, dtype="float32")
                     .reshape(1, 600, 600))
        with rasterio.open(
                self.src, "w", driver="GTiff", width=600, height=600,
                count=1, dtype="float32", crs="EPSG:32632", nodata=-9999.0,
                transform=from_origin(450000, 5250000, 100, 100)) as d:
            d.write(self.data)
            d.update_tags(source="unit-test")

    def test_window_matches_source_pixels_and_metadata(self):
        import rasterio
        from rasterio.warp import transform_bounds
        # roughly the central 20 km of the raster, expressed in lon/lat
        left, b, r, t = transform_bounds("EPSG:32632", "EPSG:4326",
                                      470000, 5200000, 490000, 5230000)
        out = Path(self.tmp.name) / "sub.tif"
        res = subset.subset_cog(self.src, (left, b, r, t), out)
        with rasterio.open(self.src) as s, rasterio.open(out) as o:
            self.assertEqual(o.crs, s.crs)
            self.assertEqual(o.nodata, -9999.0)
            self.assertEqual(o.dtypes, s.dtypes)
            self.assertLess(o.width * o.height, s.width * s.height)
            self.assertEqual(o.tags().get("source"), "unit-test")
            # pixel-exact against the source window
            win = rasterio.windows.Window(
                round((o.transform.c - s.transform.c) / 100),
                round((s.transform.f - o.transform.f) / 100),
                o.width, o.height)
            self.assertTrue((s.read(window=win) == o.read()).all())
            self.assertEqual(o.block_shapes[0], (256, 256))
        self.assertEqual(res["window"]["width"], o_width(out))
        self.assertEqual(res["sha256"], subset.sha256_file(out))
        # covers the requested area (to within one pixel of padding)
        rb = res["raster"]["bounds"]
        self.assertLessEqual(rb["west"], left + 1e-3)
        self.assertGreaterEqual(rb["east"], r - 1e-3)

    def test_no_overlap_raises(self):
        with self.assertRaises(ValueError):
            subset.subset_cog(self.src, (-10, -10, -9, -9),
                              Path(self.tmp.name) / "x.tif")

    def test_subset_leaves_no_locked_or_temp_files(self):
        # Regression for #194: a leaked mkstemp fd / unclosed dataset kept
        # the temp COG locked on Windows (PermissionError on unlink) and
        # could leave tmp*.tif litter behind on any platform.
        import os
        from rasterio.warp import transform_bounds
        left, b, r, t = transform_bounds("EPSG:32632", "EPSG:4326",
                                      470000, 5200000, 490000, 5230000)
        out = Path(self.tmp.name) / "sub.tif"
        subset.subset_cog(self.src, (left, b, r, t), out)
        leftovers = [p for p in Path(self.tmp.name).glob("tmp*.tif*")
                     if p != out]
        self.assertEqual(leftovers, [])
        # every produced file must be removable/renamable (Windows lock check)
        for p in Path(self.tmp.name).glob("*.tif*"):
            os.rename(p, p)


def o_width(p):
    import rasterio
    with rasterio.open(p) as o:
        return o.width


if __name__ == "__main__":
    unittest.main()
