#!/usr/bin/env python3
"""Tile BUILD_VERSION gates partition idempotency keys."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.tile.engine import BUILD_VERSION, _canonical_mvt_feature  # noqa: E402


class TileBuildVersionTest(unittest.TestCase):
    def test_canonical_encode_era_is_1_3(self):
        self.assertEqual(BUILD_VERSION, "1.3")

    def test_canonical_feature_sorts_properties(self):
        f = {
            "_layer": "x",
            "properties": {"name": "n", "class": "c"},
            "geometry": {"type": "Point", "coordinates": [0, 0]},
        }
        c = _canonical_mvt_feature(f)
        self.assertEqual(list(c["properties"]), ["class", "name"])


if __name__ == "__main__":
    unittest.main()
