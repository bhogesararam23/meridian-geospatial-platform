#!/usr/bin/env python3
"""Tile BUILD_VERSION gates partition idempotency keys."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.tile.engine import BUILD_VERSION, _canonical_mvt_feature  # noqa: E402
from meridian.tile.jobs import _distinct_tileset_base, _recorded_build_version  # noqa: E402


class _FakeConn:
    def __init__(self, row):
        self.row = row

    def execute(self, _sql, _params):
        return self

    def fetchone(self):
        return self.row


class TileBuildVersionTest(unittest.TestCase):
    def test_canonical_encode_era_is_1_4(self):
        self.assertEqual(BUILD_VERSION, "1.4")

    def test_canonical_feature_sorts_properties(self):
        f = {
            "_layer": "x",
            "properties": {"name": "n", "class": "c"},
            "geometry": {"type": "Point", "coordinates": [0, 0]},
        }
        c = _canonical_mvt_feature(f)
        self.assertEqual(list(c["properties"]), ["class", "name"])

    def test_missing_recorded_build_version_is_none(self):
        self.assertIsNone(_recorded_build_version({}))
        self.assertIsNone(_recorded_build_version(None))
        self.assertEqual(_recorded_build_version({"build_version": "1.3"}),
                         "1.3")

    def test_distinct_key_when_recorded_build_version_missing(self):
        conn = _FakeConn((0, 8, {"layers": ["place"]}))
        key = _distinct_tileset_base(
            conn, "rel-nl", ["webmerc"], {"webmerc": [0, 8]}, "1.4")
        self.assertEqual(key, "rel-nl-b1.4")

    def test_same_build_version_keeps_default_key(self):
        conn = _FakeConn((0, 8, {"build_version": "1.4"}))
        key = _distinct_tileset_base(
            conn, "rel-nl", ["webmerc"], {"webmerc": [0, 8]}, "1.4")
        self.assertIsNone(key)


if __name__ == "__main__":
    unittest.main()
