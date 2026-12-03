"""Raster tile cache tests (GEO-0009 §8)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from meridian.raster.cache import TileCache, render_key

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _ts(**kw):
    base = {"asset_id": "a1", "cog_sha256": "s" * 64,
            "generation": 1, "tileset_key": "t1",
            "config": {"bands": [1], "format": "png",
                       "resampling": "nearest", "tile_size": 256}}
    base.update(kw)
    return base


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.cache = TileCache(root=self.td.name, max_bytes=10_000)

    def tearDown(self):
        self.td.cleanup()

    def test_miss_then_hit(self):
        calls = []
        def render():
            calls.append(1)
            return PNG
        k = render_key(_ts(), 10, 1, 2, "png")
        d1 = self.cache.get_or_render(k, render)
        d2 = self.cache.get_or_render(k, render)
        self.assertEqual(d1, PNG)
        self.assertEqual(d2, PNG)
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.cache.stats()["hits"], 1)
        self.assertEqual(self.cache.stats()["misses"], 1)

    def test_key_includes_generation_and_config(self):
        k1 = render_key(_ts(), 1, 0, 0, "png")
        k2 = render_key(_ts(generation=2), 1, 0, 0, "png")
        k3 = render_key(_ts(config={"bands": [2], "format": "png"}),
                        1, 0, 0, "png")
        k4 = render_key(_ts(), 1, 0, 0, "webp")
        self.assertEqual(len({k1, k2, k3, k4}), 4)

    def test_corruption_detected_and_recomputed(self):
        k = render_key(_ts(), 5, 3, 3, "png")
        self.cache.put(k, b"GARBAGE!!")
        calls = []
        def render():
            calls.append(1)
            return PNG
        out = self.cache.get_or_render(k, render)
        self.assertEqual(out, PNG)
        self.assertEqual(len(calls), 1)
        self.assertGreaterEqual(self.cache.stats()["corrupt"], 1)

    def test_eviction_bounded(self):
        tiny = TileCache(root=self.td.name, max_bytes=200)
        for i in range(20):
            tiny.put(f"key{i:04d}", PNG + bytes([i]) * 100)
        self.assertLessEqual(tiny.stats()["bytes"], 200 + len(PNG))
        self.assertGreater(tiny.stats()["evictions"], 0)

    def test_disabled_cache_passthrough(self):
        os.environ["MERIDIAN_RASTER_CACHE"] = "0"
        try:
            c = TileCache(root=self.td.name)
            self.assertFalse(c.enabled)
            self.assertIsNone(c.get("anything"))
        finally:
            del os.environ["MERIDIAN_RASTER_CACHE"]


if __name__ == "__main__":
    unittest.main()
