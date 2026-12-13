"""Unit test for local PMTiles Range smoke helper."""
from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PmtilesRangeSmokeTest(unittest.TestCase):
    def test_range_returns_magic(self):
        from pmtiles.writer import Writer
        from pmtiles.tile import Compression, TileType, zxy_to_tileid
        from benchmarks.pmtiles_range_smoke import smoke

        buf = io.BytesIO()
        w = Writer(buf)
        w.write_tile(zxy_to_tileid(0, 0, 0), b"\x1a\x00")
        w.finalize(
            {"version": 3,
             "tile_compression": Compression.NONE,
             "tile_type": TileType.MVT},
            {"name": "range-smoke", "format": "pbf"},
        )
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "t.pmtiles"
            path.write_bytes(buf.getvalue())
            r = smoke(path)
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["status"], 206)
            self.assertEqual(r["magic"], "PMTiles")


if __name__ == "__main__":
    unittest.main()
