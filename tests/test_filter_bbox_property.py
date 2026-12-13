"""Property checks for AABB / multi-box point filters."""
from __future__ import annotations

import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import (  # noqa: E402
    filter_points_in_aabb, filter_points_in_boxes, split_lonlat_bbox,
)


class FilterBboxPropertyTest(unittest.TestCase):
    def test_aabb_matches_naive(self):
        rng = random.Random(42)
        for _ in range(40):
            minx, maxx = sorted((rng.uniform(-100, 100), rng.uniform(-100, 100)))
            if maxx - minx < 1e-6:
                maxx = minx + 1.0
            miny, maxy = sorted((rng.uniform(-80, 80), rng.uniform(-80, 80)))
            if maxy - miny < 1e-6:
                maxy = miny + 1.0
            pts = [[rng.uniform(-120, 120), rng.uniform(-85, 85)] for _ in range(80)]
            got = filter_points_in_aabb(pts, minx, miny, maxx, maxy)
            expect = [
                i for i, (lon, lat) in enumerate(pts)
                if minx <= lon <= maxx and miny <= lat <= maxy
            ]
            self.assertEqual(got, expect)

    def test_boxes_union_dedup_and_order(self):
        rng = random.Random(7)
        for _ in range(25):
            # Random wrapping query → 1–2 boxes
            a = rng.uniform(-180, 180)
            b = rng.uniform(-180, 180)
            min_lat, max_lat = -20.0, 20.0
            boxes = split_lonlat_bbox(a, min_lat, b, max_lat)
            pts = [[rng.uniform(-180, 180), rng.uniform(-30, 30)] for _ in range(60)]
            got = filter_points_in_boxes(pts, boxes)
            # Semantics: box-major then point-major, de-duplicated.
            seen = set()
            expect = []
            for bx in boxes:
                for i, (lon, lat) in enumerate(pts):
                    if i in seen:
                        continue
                    if bx[0] <= lon <= bx[2] and bx[1] <= lat <= bx[3]:
                        seen.add(i)
                        expect.append(i)
            self.assertEqual(got, expect)

    def test_empty_boxes_empty_result(self):
        self.assertEqual(filter_points_in_boxes([[0.0, 0.0]], []), [])


if __name__ == "__main__":
    unittest.main()
