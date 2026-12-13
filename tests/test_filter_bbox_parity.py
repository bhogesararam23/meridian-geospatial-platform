"""Python inclusive AABB filter vs Rust filter-bbox CLI."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import (  # noqa: E402
    filter_points_in_aabb, filter_points_in_boxes, split_lonlat_bbox,
)


def _geo_bin() -> Path | None:
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo",
    ):
        if p.is_file():
            return p
    return None


class FilterBboxParityTest(unittest.TestCase):
    def test_inclusive_edges_python(self):
        pts = [[0.0, 0.0], [1.0, 0.5], [1.0001, 0.0], [-0.5, 0.5], [0.5, 0.5]]
        self.assertEqual(
            filter_points_in_aabb(pts, 0.0, 0.0, 1.0, 1.0), [0, 1, 4])

    def test_rejects_wrapping(self):
        with self.assertRaises(ValueError):
            filter_points_in_aabb([[0.0, 0.0]], 170.0, -10.0, -170.0, 10.0)

    def test_boxes_across_antimeridian(self):
        pts = [[175.0, 0.0], [-175.0, 0.0], [0.0, 0.0]]
        boxes = split_lonlat_bbox(170.0, -10.0, -170.0, 10.0)
        hit = filter_points_in_boxes(pts, boxes)
        self.assertEqual(hit, [0, 1])

    def test_rust_filter_boxes_cli(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        pts = [[175.0, 0.0], [-175.0, 0.0], [0.0, 0.0]]
        boxes = split_lonlat_bbox(170.0, -10.0, -170.0, 10.0)
        payload = {"points": pts, "boxes": [list(b) for b in boxes]}
        proc = subprocess.run(
            [str(bin_path), "filter-boxes"],
            input=json.dumps(payload), check=True, capture_output=True, text=True)
        rust = json.loads(proc.stdout)
        self.assertEqual(rust["indices"], filter_points_in_boxes(pts, boxes))

    def test_inclusive_edges(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        pts = [[0.0, 0.0], [1.0, 0.5], [1.0001, 0.0], [-0.5, 0.5], [0.5, 0.5]]
        minx, miny, maxx, maxy = 0.0, 0.0, 1.0, 1.0
        expect = filter_points_in_aabb(pts, minx, miny, maxx, maxy)
        proc = subprocess.run(
            [str(bin_path), "filter-bbox",
             "--minx", str(minx), "--miny", str(miny),
             "--maxx", str(maxx), "--maxy", str(maxy)],
            input=json.dumps(pts),
            check=True, capture_output=True, text=True)
        got = json.loads(proc.stdout)["indices"]
        self.assertEqual(got, expect)


if __name__ == "__main__":
    unittest.main()
