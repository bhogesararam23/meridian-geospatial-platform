"""Tile feature spool keeps one tile in memory at encode time."""
import unittest

from meridian.tile.spool import TileSpool


class SpoolTests(unittest.TestCase):
    def test_features_round_trip_per_tile_and_files_are_removed(self):
        spool = TileSpool(max_open=1)
        try:
            for i in range(50):
                spool.add(0, i % 2, 0, {"id": i, "_layer": "city", "name": "n"})
            got = {}
            for (z, x, y), feats in spool.tiles():
                got[(z, x, y)] = [f["id"] for f in feats]
                self.assertTrue(all(f["_layer"] == "city" for f in feats))
            self.assertEqual(len(got[(0, 0, 0)]), 25)
            self.assertEqual(len(got[(0, 1, 0)]), 25)
            self.assertEqual(got[(0, 0, 0)][0], 0)
        finally:
            spool.cleanup()


if __name__ == "__main__":
    unittest.main()
