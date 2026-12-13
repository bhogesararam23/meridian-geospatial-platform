"""TileSpool resume from an existing directory after interruption."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.spool import TileSpool, parse_spool_filename  # noqa: E402


class TileSpoolResumeTest(unittest.TestCase):
    def test_parse_filename(self):
        self.assertEqual(parse_spool_filename("3_1_2.ndjson"), (3, 1, 2))
        self.assertIsNone(parse_spool_filename("junk.txt"))

    def test_resume_reindexes(self):
        with tempfile.TemporaryDirectory() as td:
            s1 = TileSpool(dir=td)
            s1.add(1, 0, 0, {"id": 1, "geometry": {"type": "Point"}})
            s1.add(1, 0, 1, {"id": 2, "geometry": {"type": "Point"}})
            s1.close()
            # Simulate process death: leave files, drop object
            s2 = TileSpool(dir=td)
            pending = s2.pending_tiles()
            self.assertEqual(pending, [(1, 0, 0), (1, 0, 1)])
            keys = [k for k, _ in s2.tiles()]
            self.assertEqual(keys, [(1, 0, 0), (1, 0, 1)])
            s2.cleanup()  # not owned — must not delete td
            self.assertTrue(os.path.isdir(td))


if __name__ == "__main__":
    unittest.main()
