#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.tile.shard_plan import (  # noqa: E402
    plan_shards, shard_balance, shard_index,
)
from meridian.tile.spool import TileSpool  # noqa: E402


class TileShardPlanTest(unittest.TestCase):
    def test_stable_shards_and_balance(self):
        tiles = [(8, x, y) for x in range(4) for y in range(4)]
        a = plan_shards(tiles, shards=4)
        b = plan_shards(tiles, shards=4)
        self.assertEqual(a, b)
        self.assertEqual(sum(len(s) for s in a), 16)
        bal = shard_balance(a)
        self.assertEqual(bal["total_tiles"], 16)
        self.assertLessEqual(bal["spread"], 4)
        self.assertEqual(shard_index(8, 0, 0, shards=4),
                         shard_index(8, 0, 0, shards=4))

    def test_recovery_report(self):
        with tempfile.TemporaryDirectory() as td:
            s = TileSpool(dir=td)
            s.add(2, 0, 0, {"id": 1})
            s.add(2, 0, 1, {"id": 2})
            s.close()
            s2 = TileSpool(dir=td)
            rep = s2.recovery_report()
            self.assertEqual(rep["pending_count"], 2)
            self.assertEqual(rep["by_zoom"], {2: 2})
            self.assertGreater(rep["bytes_on_disk"], 0)
            self.assertFalse(rep["owned_temp"])
            self.assertTrue(os.path.isdir(td))


if __name__ == "__main__":
    unittest.main()
