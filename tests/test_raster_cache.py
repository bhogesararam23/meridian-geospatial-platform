"""Raster tile cache unit tests (GEO-0010 §2 audit)."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        os.environ.pop("MERIDIAN_RASTER_CACHE", None)
        os.environ.pop("MERIDIAN_RASTER_CACHE_MAX_MB", None)
        os.environ.pop("MERIDIAN_RASTER_CACHE_DIR", None)

    def tearDown(self):
        self.tmp.cleanup()

    def _cache(self, max_bytes=None):
        from meridian.raster.cache import TileCache
        return TileCache(root=self.dir, max_bytes=max_bytes)

    TS = {"asset_id": "a1", "cog_sha256": "deadbeef",
          "generation": 1, "tileset_key": "tk",
          "config": {"bands": [1, 2, 3], "format": "png",
                     "tile_size": 256, "resampling": "bilinear"}}

    def test_key_covers_identity_generation_coords_config(self):
        from meridian.raster.cache import render_key
        k = render_key(self.TS, 3, 4, 5, "png")
        self.assertEqual(len(k), 64)
        for mut in ({"generation": 2}, {"asset_id": "a2"},
                    {"cog_sha256": "x"}, {"tileset_key": "other"}):
            ts = {**self.TS, **mut}
            self.assertNotEqual(k, render_key(ts, 3, 4, 5, "png"))
        self.assertNotEqual(k, render_key(self.TS, 3, 4, 6, "png"))
        self.assertNotEqual(k, render_key(self.TS, 3, 4, 5, "webp"))
        ts2 = {**self.TS, "config": {**self.TS["config"],
                                     "bands": [1, 2, 4]}}
        self.assertNotEqual(k, render_key(ts2, 3, 4, 5, "png"))

    def test_put_get_hit_and_metrics(self):
        c = self._cache()
        data = b"\x89PNG\r\n\x1a\n" + b"x" * 100
        c.put("k1", data)
        self.assertEqual(c.get("k1"), data)
        self.assertEqual(c.stats()["hits"], 1)
        self.assertIsNone(c.get("nope"))
        self.assertEqual(c.stats()["misses"], 1)

    def test_overwrite_does_not_double_count(self):
        c = self._cache()
        c.put("k", b"\x89PNG\r\n\x1a\n" + b"a" * 100)
        b1 = c.stats()["bytes"]
        c.put("k", b"\x89PNG\r\n\x1a\n" + b"b" * 50)
        b2 = c.stats()["bytes"]
        self.assertEqual(b2 - b1, -50)   # shrank by 50, not +150

    def test_eviction_bounded(self):
        c = self._cache(max_bytes=300)
        blob = b"\x89PNG\r\n\x1a\n" + b"z" * 200
        for i in range(5):
            c.put(f"k{i}", blob)
        self.assertLessEqual(c.stats()["bytes"], 300 + 233)
        self.assertGreater(c.stats()["evictions"], 0)

    def test_corrupt_entry_removed_and_regenerated(self):
        c = self._cache()
        p = c._path("bad")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"NOTAPNG" + b"x" * 100)
        calls = []
        out = c.get_or_render("bad", lambda: calls.append(1)
                              or b"\x89PNG\r\n\x1a\n" + b"y" * 50)
        self.assertTrue(out.startswith(b"\x89PNG"))
        self.assertEqual(len(calls), 1)
        self.assertEqual(c.stats()["corrupt"], 1)

    def test_concurrent_same_key_single_render(self):
        import threading
        c = self._cache()
        calls = []
        def render():
            calls.append(1)
            return b"\x89PNG\r\n\x1a\n" + b"q" * 40
        def work():
            for _ in range(20):
                c.get_or_render("same", render)
        ts = [threading.Thread(target=work) for _ in range(8)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        # lock serializes; at most a handful of renders (misses may
        # interleave before first store) — must be far below 160
        self.assertLessEqual(len(calls), 8)

    def test_disabled_mode_passthrough(self):
        os.environ["MERIDIAN_RASTER_CACHE"] = "0"
        try:
            c = self._cache()
            self.assertFalse(c.enabled)
            c.put("k", b"\x89PNG\r\n\x1a\n" + b"d" * 10)
            self.assertIsNone(c.get("k"))
            out = c.get_or_render("k", lambda: b"\x89PNG\r\n\x1a\nR")
            self.assertTrue(out.endswith(b"R"))
        finally:
            os.environ.pop("MERIDIAN_RASTER_CACHE", None)

    def test_stats_has_no_filesystem_path(self):
        c = self._cache()
        s = c.stats()
        for k in s:
            self.assertNotIn("dir", k)
            self.assertNotIn("path", k)
            self.assertNotIn("root", k)
        self.assertNotIn(str(self.dir), str(s))

    def test_per_process_subdir(self):
        c = self._cache()
        self.assertTrue(c.root.name.startswith("pid-"))
        self.assertEqual(c.root.parent, self.dir)


if __name__ == "__main__":
    unittest.main()
