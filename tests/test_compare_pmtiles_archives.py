"""Unit tests for PMTiles archive compare helper (tiny synthetic archives)."""
from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ComparePmtilesTest(unittest.TestCase):
    def _write_archive(self, path: Path, tiles: dict[tuple, bytes]) -> None:
        from pmtiles.writer import Writer
        from pmtiles.tile import Compression, TileType, zxy_to_tileid

        buf = io.BytesIO()
        w = Writer(buf)
        for (z, x, y), data in sorted(tiles.items()):
            w.write_tile(zxy_to_tileid(z, x, y), data)
        w.finalize(
            {"version": 3,
             "tile_compression": Compression.NONE,
             "tile_type": TileType.MVT},
            {"name": "compare-fixture", "format": "pbf"},
        )
        path.write_bytes(buf.getvalue())

    def test_identical_archives(self):
        from benchmarks.compare_pmtiles_archives import compare

        tiles = {(0, 0, 0): b"\x1a\x00", (1, 0, 0): b"\x1a\x01"}
        with tempfile.TemporaryDirectory() as td:
            a = Path(td) / "a.pmtiles"
            b = Path(td) / "b.pmtiles"
            self._write_archive(a, tiles)
            self._write_archive(b, tiles)
            r = compare(a, b)
            self.assertTrue(r["byte_identical_tiles"])
            self.assertTrue(r["archive_bytes_equal"])
            self.assertEqual(r["compressed_payload_mismatches"], 0)

    def test_payload_mismatch(self):
        from benchmarks.compare_pmtiles_archives import compare

        with tempfile.TemporaryDirectory() as td:
            a = Path(td) / "a.pmtiles"
            b = Path(td) / "b.pmtiles"
            self._write_archive(a, {(0, 0, 0): b"\x1a\x00"})
            self._write_archive(b, {(0, 0, 0): b"\x1a\x01"})
            r = compare(a, b)
            self.assertFalse(r["byte_identical_tiles"])
            self.assertEqual(r["compressed_payload_mismatches"], 1)


if __name__ == "__main__":
    unittest.main()
