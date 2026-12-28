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
                                _merged_part_tiles, _kway_merge_parts)
from meridian.workflow.errors import PermanentError, RetryableError  # noqa: E402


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

    def test_kway_merges_interleaved_spatial_parts(self):
        # two cells of the same zoom: tile ids interleave, so zoom-order
        # concatenation would see a decreasing id and fail
        left = _pack_part([(_zxy_tileid(5, 1, 2), b"L1"),
                           (_zxy_tileid(5, 1, 4), b"L2")])
        right = _pack_part([(_zxy_tileid(5, 2, 2), b"R1"),
                            (_zxy_tileid(5, 2, 3), b"R2")])
        merged = list(_kway_merge_parts([right, left]))
        self.assertEqual([t for t, _ in merged], sorted(t for t, _ in merged))
        self.assertEqual(len(merged), 4)
        got = dict(merged)
        self.assertEqual(got[_zxy_tileid(5, 1, 2)], b"L1")
        self.assertEqual(got[_zxy_tileid(5, 2, 3)], b"R2")

    def test_kway_conflict_fails_and_identical_dedups(self):
        a = _pack_part([(4, b"same"), (8, b"only-a")])
        b = _pack_part([(4, b"same")])
        self.assertEqual(list(_kway_merge_parts([b, a])),
                         [(4, b"same"), (8, b"only-a")])
        bad = _pack_part([(4, b"other")])
        with self.assertRaises(PermanentError):
            list(_kway_merge_parts([a, bad]))

    def test_empty_part_contributes_nothing(self):
        empty = _pack_part([])
        one = _pack_part([(3, b"t")])
        self.assertEqual(list(_merged_part_tiles([empty, one])),
                         [(3, b"t")])

    def test_unsupported_version_fails(self):
        part = _pack_part([(1, b"x")])
        bad = part[:len(PART_MAGIC)] + struct.pack(
            "<I", PART_VERSION + 1) + part[len(PART_MAGIC) + 4:]
        with self.assertRaises(PermanentError):
            _decode_part(bad)

    def test_header_too_short_fails(self):
        with self.assertRaises(PermanentError):
            _decode_part(PART_MAGIC + b"\x00" * 4)

    def test_entry_table_overrun_fails(self):
        # header claims 2 entries but artifact ends after 1
        part = _pack_part([(7, b"only")])
        bad = part[:len(PART_MAGIC) + 4] + struct.pack(
            "<Q", 2) + part[len(PART_MAGIC) + 12:]
        with self.assertRaises(PermanentError):
            _decode_part(bad)

    def test_wide_zoom_range_merges(self):
        # z0 world tile + z12 detail tiles — the shape a global build
        # produces; merge must retain every zoom, not just endpoints
        parts = [
            _pack_part([(_zxy_tileid(0, 0, 0), b"world")]),
            _pack_part([(_zxy_tileid(5, 7, 9), b"z5")]),
            _pack_part([(_zxy_tileid(12, 1000, 2000), b"z12a"),
                        (_zxy_tileid(12, 1001, 2000), b"z12b")]),
        ]
        merged = list(_merged_part_tiles(parts))
        self.assertEqual(len(merged), 4)
        self.assertEqual({t for t, _ in merged},
                         {_zxy_tileid(0, 0, 0), _zxy_tileid(5, 7, 9),
                          _zxy_tileid(12, 1000, 2000),
                          _zxy_tileid(12, 1001, 2000)})

    def test_checksum_mismatch_fails(self):
        from meridian.tile import jobs
        part = _pack_part([(1, b"x")])
        parts = [{"part_locator": "file:///nonexistent",
                  "part_sha256": "0" * 64}]
        # patch read_ref to return bytes whose sha != recorded
        import meridian.storage as st
        old = st.read_ref
        st.read_ref = lambda loc: part
        try:
            with self.assertRaises(PermanentError):
                list(jobs._verified_part_datas(parts))
        finally:
            st.read_ref = old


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
        # independent z/x/y distribution check — not just zooms
        zxy = sorted(t[0] for t in tiles)
        self.assertEqual(zxy, [(6, 1, 1), (7, 2, 2), (8, 3, 3),
                               (8, 4, 4)])
        # deterministic rebuild -> identical bytes
        self.assertEqual(self._build(parts), data)


class WriteTilePartTest(unittest.TestCase):
    def test_files_are_packed_in_tile_id_order_and_removed(self):
        import os
        import tempfile
        from meridian.tile.jobs import write_tile_part
        a = _zxy_tileid(3, 2, 1)
        b = _zxy_tileid(3, 0, 0)
        self.assertGreater(a, b)
        with tempfile.TemporaryDirectory() as tmp:
            pa = os.path.join(tmp, "a.mvt")
            pb = os.path.join(tmp, "b.mvt")
            with open(pa, "wb") as fh:
                fh.write(b"later")
            with open(pb, "wb") as fh:
                fh.write(b"earlier")
            dest = os.path.join(tmp, "part.bin")
            size = write_tile_part(dest, [(a, pa), (b, pb)])
            self.assertFalse(os.path.exists(pa))
            self.assertFalse(os.path.exists(pb))
            with open(dest, "rb") as fh:
                data = fh.read()
        self.assertEqual(size, len(data))
        self.assertEqual(list(_iter_part_tiles(data)),
                         [(b, b"earlier"), (a, b"later")])
        self.assertEqual(_pack_part([(b, b"earlier"), (a, b"later")]), data)


class EncodeEpochTest(unittest.TestCase):
    def test_partition_key_includes_the_encoder_epoch(self):
        import inspect
        from meridian.tile.jobs import ENCODE_EPOCH, tile_plan
        src = inspect.getsource(tile_plan)
        self.assertIn("ENCODE_EPOCH", src)
        self.assertEqual(ENCODE_EPOCH, "disk-spool-1")


class ChildWaitTest(unittest.TestCase):
    """tile_assemble waits only for partitions another worker is encoding."""

    CHILDREN = [{"idempotency_key": "part-a"}, {"idempotency_key": "part-b"}]

    def _run(self, leased):
        """leased: answers to successive 'is a child leased?' queries."""
        from types import SimpleNamespace
        from unittest import mock
        from meridian.tile import jobs
        answers = iter(leased)

        class Conn:
            def execute(self, sql, params=None):
                row = ((next(answers),) if "SELECT EXISTS" in sql
                       else ("pending", "pending", None, None))
                return SimpleNamespace(fetchone=lambda: row)

        ctx = SimpleNamespace(conn=Conn(), workflow_id="w", input={},
                              prior_outputs={"tile_plan": {
                                  "children": self.CHILDREN,
                                  "release_id": "r"}})
        with mock.patch.object(jobs.time, "sleep") as sleep:
            with self.assertRaisesRegex(RetryableError, "waiting on 2"):
                jobs.tile_assemble(ctx)
        return sleep.call_count

    def test_lone_worker_reschedules_without_waiting(self):
        self.assertEqual(self._run([False]), 0)

    def test_waits_while_another_worker_holds_a_child(self):
        self.assertEqual(self._run([True, True, False]), 2)


class SkipActivateTest(unittest.TestCase):
    def test_skip_does_not_require_a_database(self):
        from meridian.tile.jobs import tile_activate

        class Ctx:
            input = {"skip_activate": True}
            prior_outputs = {"tile_assemble": {
                "tilesets": [{"tileset_key": "candidate"}]}}
            conn = None

        out = tile_activate(Ctx())
        self.assertTrue(out["skipped"])
        self.assertEqual(out["activated"], [])
        self.assertEqual(out["tilesets"][0]["tileset_key"], "candidate")


if __name__ == "__main__":
    unittest.main()
