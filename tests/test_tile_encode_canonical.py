#!/usr/bin/env python3
"""Direct vs TileSpool MVT encode should be byte-identical after canonicalization."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.tile.engine import TileBuildService, _canonical_mvt_feature  # noqa: E402
from meridian.tile.spool import TileSpool  # noqa: E402


class CanonicalMvtEncodeTest(unittest.TestCase):
    def test_spool_roundtrip_bytes_match_direct(self):
        feats = [
            {
                "id": 1,
                "_layer": "places",
                "geometry": {"type": "Point", "coordinates": [10, 20]},
                "properties": {"name": "A", "class": "city"},
            },
            {
                "id": 2,
                "_layer": "roads",
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[0, 0], [1, 1]],
                },
                "properties": {"name": "R", "class": "local"},
            },
        ]
        svc = TileBuildService(conn=None)  # encode only
        direct = svc._encode_tile(feats)

        spool = TileSpool(max_open=4)
        try:
            for f in feats:
                spool.add(0, 0, 0, f)
            loaded = None
            for _key, loaded_feats in spool.tiles():
                loaded = loaded_feats
                break
        finally:
            spool.cleanup()

        self.assertIsNotNone(loaded)
        via = svc._encode_tile(loaded)
        self.assertEqual(direct, via)
        # Property bag sorted
        canon = _canonical_mvt_feature(feats[0])
        self.assertEqual(list(canon["properties"]), ["class", "name"])


if __name__ == "__main__":
    unittest.main()
