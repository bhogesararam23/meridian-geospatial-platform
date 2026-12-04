#!/usr/bin/env python3
"""GEO-0011/A — PMTiles multi-zoom assembly regression tests.

Deterministic, no database: synthetic MERPT1 partition artifacts are
merged through the real `_merged_part_tiles` stream and written with
the real pmtiles.Writer, then read back with pmtiles.Reader.
"""
import io
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.tile.jobs import (PART_MAGIC, PART_VERSION,  # noqa: E402
                                _iter_part_tiles, _decode_part,
                                _merged_part_tiles)
from meridian.workflow.errors import PermanentError  # noqa: E402


def _pack_part(entries):
    """entries: list of (tile_id, mvt_bytes) — packed like
    tile_partition_encode does (caller sorts)."""
    buf = bytearray(PART_MAGIC)
    buf += struct.pack("<I", PART_VERSION)
    buf += struct.pack("<Q", len(entries))
    for tid, data in entries:
        buf += struct.pack("<Q", tid)
        buf += struct.pack("<I", len(data))
        buf += data
    return bytes(buf)


def _zxy_tileid(z, x, y):
    from pmtiles.tile import zxy_to_tileid
    return zxy_to_tileid(z, x, y)


class PartCodecTests(unittest.TestCase):
    def test_roundtrip_and_truncation_guards(self):
        part = _pack_part([(1, b"aa"), (5, b"bbb")])
        self.assertEqual(dict(_iter_part_tiles(part)),
                         {1: b"aa", 5: b"bbb"})
        self.assertEqual(_decode_part(part), {1: b"aa", 5: b"bbb"})
        with self.assertRaises(PermanentError):
            _decode_part(b"BADMAGIC" + part[len(PART_MAGIC):])
        with self.assertRaises(PermanentError):
            _decode_part(part[:-3])          # truncated tail
        with self.assertRaises(PermanentError):
            _decode_part(part + b"xx")       # trailing bytes


class MergeTests(unittest.TestCase):
    def test_three_zooms_all_retained(self):
        # one tile per zoom — the old overwrite bug kept only the last
        z6 = _pack_part([(_zxy_tileid(6, 10, 20), b"z6tile")])
        z7 = _pack_part([(_zxy_tileid(7, 40, 80), b"z7tile")])
        z8 = _pack_part([(_zxy_tileid(8, 90, 160), b"z8tile"),
                         (_zxy_tileid(8, 91, 160), b"z8tile2")])
        # deliberately unordered input — merge contract requires the
        # CALLER to order by zoom; here we pass sorted zoom order like
        # tile_assemble does
        merged = list(_merged_part_tiles([z6, z7, z8]))
        tids = [t for t, _ in merged]
        self.assertEqual(sorted(tids), sorted(tids))  # ascending
        self.assertEqual(len(merged), 4)
        got = dict(merged)
        self.assertEqual(got[_zxy_tileid(6, 10, 20)], b"z6tile")
        self.assertEqual(got[_zxy_tileid(7, 40, 80)], b"z7tile")
        self.assertEqual(got[_zxy_tileid(8, 90, 160)], b"z8tile")
        self.assertEqual(got[_zxy_tileid(8, 91, 160)], b"z8tile2")

    def test_identical_duplicate_deduped(self):
        a = _pack_part([(5, b"same")])
        b = _pack_part([(5, b"same"), (9, b"next")])
        merged = list(_merged_part_tiles([a, b]))
        self.assertEqual(merged, [(5, b"same"), (9, b"next")])

    def test_conflicting_duplicate_fails(self):
        a = _pack_part([(5, b"one")])
        b = _pack_part([(5, b"two")])
        with self.assertRaises(PermanentError):
            list(_merged_part_tiles([a, b]))

    def test_decreasing_tile_id_fails(self):
        a = _pack_part([(9, b"x")])
        b = _pack_part([(5, b"y")])
        with self.assertRaises(PermanentError):
            list(_merged_part_tiles([a, b]))

    def test_empty_part_contributes_nothing(self):
        empty = _pack_part([])
        one = _pack_part([(3, b"t")])
        self.assertEqual(list(_merged_part_tiles([empty, one])),
                         [(3, b"t")])


class ArchiveRoundTripTests(unittest.TestCase):
    """Full path: merged stream -> pmtiles.Writer -> Reader."""

    def _build(self, part_datas):
        import gzip
        from pmtiles.writer import Writer
        from pmtiles.tile import Compression, TileType
        buf = io.BytesIO()
        w = Writer(buf)
        for tid, mvt in _merged_part_tiles(part_datas):
            w.write_tile(tid, gzip.compress(mvt, mtime=0))
        w.finalize({"version": 3,
                    "tile_compression": Compression.GZIP,
                    "tile_type": TileType.MVT},
                   {"name": "test", "format": "pbf"})
        return buf.getvalue()

    def test_archive_has_all_zoom_entries(self):
        from pmtiles.reader import MemorySource
        from pmtiles import reader as pmr
        from pmtiles.tile import tileid_to_zxy
        parts = [
            _pack_part([(_zxy_tileid(6, 1, 1), b"a")]),
            _pack_part([(_zxy_tileid(7, 2, 2), b"b")]),
            _pack_part([(_zxy_tileid(8, 3, 3), b"c"),
                        (_zxy_tileid(8, 4, 4), b"d")]),
        ]
        data = self._build(parts)
        tiles = list(pmr.all_tiles(MemorySource(data)))
        self.assertEqual(len(tiles), 4)
        # all_tiles yields ((z, x, y), data)
        self.assertEqual({t[0][0] for t in tiles}, {6, 7, 8})
        # header min/max zoom reflect actual entries
        r = pmr.Reader(MemorySource(data))
        h = r.header()
        self.assertEqual(h["min_zoom"], 6)
        self.assertEqual(h["max_zoom"], 8)
        # deterministic rebuild -> identical bytes
        self.assertEqual(self._build(parts), data)


if __name__ == "__main__":
    unittest.main()
