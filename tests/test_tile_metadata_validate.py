#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.metadata_validate import (  # noqa: E402
    validate_tileset_batch,
    validate_tileset_record,
)


class TileMetadataValidateTest(unittest.TestCase):
    def test_ok_and_bad(self):
        good = {
            "tileset_id": "ts1",
            "min_zoom": 0,
            "max_zoom": 8,
            "pmtiles_sha256": "a" * 64,
            "status": "ready",
            "tile_count": 10,
        }
        r = validate_tileset_record(good)
        self.assertTrue(r["ok"])
        self.assertFalse(r["activatable"])

        bad = dict(good)
        bad["max_zoom"] = -1
        bad["pmtiles_sha256"] = "zz"
        self.assertFalse(validate_tileset_record(bad)["ok"])

        batch = validate_tileset_batch([good, bad])
        self.assertEqual(batch["ok_count"], 1)
        self.assertEqual(batch["fail_count"], 1)


if __name__ == "__main__":
    unittest.main()
