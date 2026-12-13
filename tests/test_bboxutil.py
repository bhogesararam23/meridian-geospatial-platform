"""Antimeridian bbox split used by search viewbox wrapping."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import overlaps_any, split_lonlat_bbox  # noqa: E402


class BboxUtilTest(unittest.TestCase):
    def test_non_wrapping(self):
        self.assertEqual(
            split_lonlat_bbox(-10, 0, 10, 5),
            [(-10.0, 0.0, 10.0, 5.0)])

    def test_wrapping(self):
        self.assertEqual(
            split_lonlat_bbox(170, -10, -170, 10),
            [(170.0, -10.0, 180.0, 10.0), (-180.0, -10.0, -170.0, 10.0)])

    def test_overlaps_either_side(self):
        boxes = split_lonlat_bbox(170, -10, -170, 10)
        self.assertTrue(overlaps_any((175, -1, 176, 1), boxes))
        self.assertTrue(overlaps_any((-175, -1, -174, 1), boxes))
        self.assertFalse(overlaps_any((0, -1, 1, 1), boxes))

    def test_server_bbox_accepts_wrap(self):
        from meridian.search.server import _bbox
        boxes = _bbox("170,-10,-170,10")
        self.assertEqual(len(boxes), 2)
        self.assertEqual(boxes[0][0], 170.0)


if __name__ == "__main__":
    unittest.main()
