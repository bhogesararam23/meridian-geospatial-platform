#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.deterministic_archive import (  # noqa: E402
    build_tile_manifest,
)


class TileDeterministicArchiveTest(unittest.TestCase):
    def test_stable_digest(self):
        entries = [
            {"z": 6, "x": 34, "y": 21, "digest": "bb" * 32},
            {"z": 6, "x": 33, "y": 21, "digest": "aa" * 32},
        ]
        a = build_tile_manifest(
            tileset_id="demo", release_id="r1", entries=entries)
        b = build_tile_manifest(
            tileset_id="demo", release_id="r1",
            entries=list(reversed(entries)))
        self.assertEqual(a["manifest_sha256"], b["manifest_sha256"])
        self.assertEqual(a["tiles"][0]["key"], "6/33/21")
        self.assertFalse(a["activatable"])
        self.assertFalse(a["written"])


if __name__ == "__main__":
    unittest.main()
