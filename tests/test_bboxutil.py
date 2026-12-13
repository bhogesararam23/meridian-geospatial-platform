"""Antimeridian bbox split used by search viewbox wrapping."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import (  # noqa: E402
    destination_point, expand_lonlat_bbox, haversine_batch_m,
    initial_bearing_deg, normalize_lon, overlaps_any, radius_bbox,
    split_lonlat_bbox,
)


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

    def test_radius_bbox_equator_one_km(self):
        mnx, mny, mxx, mxy = radius_bbox(0.0, 0.0, 1000.0)
        self.assertLess(mnx, 0.0)
        self.assertGreater(mxx, 0.0)
        self.assertLess(mny, 0.0)
        self.assertGreater(mxy, 0.0)
        # ~1 km ≈ 0.009° at equator
        self.assertAlmostEqual(mxx, -mnx, places=6)
        self.assertAlmostEqual(mxy, -mny, places=6)
        self.assertGreater(mxx, 0.008)
        self.assertLess(mxx, 0.010)

    def test_radius_bbox_zero(self):
        self.assertEqual(radius_bbox(-75.5, 39.7, 0.0),
                         (-75.5, 39.7, -75.5, 39.7))

    def test_radius_bbox_antimeridian(self):
        mnx, mny, mxx, mxy = radius_bbox(179.9, 0.0, 50_000.0)
        self.assertGreater(mnx, mxx)  # wrapping form
        boxes = split_lonlat_bbox(mnx, mny, mxx, mxy)
        self.assertEqual(len(boxes), 2)

    def test_destination_due_east_equator(self):
        import math
        d = 6_371_000.0 * math.radians(1.0)
        lon, lat = destination_point(0.0, 0.0, 90.0, d)
        self.assertAlmostEqual(lon, 1.0, places=6)
        self.assertAlmostEqual(lat, 0.0, places=9)

    def test_radius_bbox_contains_cardinal_and_diagonal(self):
        """Every point at 0.99×radius on 45° bearings sits inside the AABB."""
        from meridian.search.rank import _haversine_m
        lon0, lat0, r = -75.55, 39.75, 50_000.0
        mnx, mny, mxx, mxy = radius_bbox(lon0, lat0, r)
        boxes = split_lonlat_bbox(mnx, mny, mxx, mxy)

        def inside(lon, lat):
            return any(w <= lon <= e and s <= lat <= n for w, s, e, n in boxes)

        for brg in range(0, 360, 45):
            lon, lat = destination_point(lon0, lat0, float(brg), r * 0.99)
            self.assertLessEqual(_haversine_m(lon0, lat0, lon, lat), r)
            self.assertTrue(inside(lon, lat), (brg, lon, lat, boxes))

    def test_expand_lonlat_bbox_contains_original(self):
        boxes = expand_lonlat_bbox(-1.0, 0.0, 1.0, 1.0, 5_000.0)
        self.assertEqual(len(boxes), 1)
        w, s, e, n = boxes[0]
        self.assertLessEqual(w, -1.0)
        self.assertLessEqual(s, 0.0)
        self.assertGreaterEqual(e, 1.0)
        self.assertGreaterEqual(n, 1.0)

    def test_expand_zero_is_identity_split(self):
        self.assertEqual(
            expand_lonlat_bbox(-10, 0, 10, 5, 0),
            [(-10.0, 0.0, 10.0, 5.0)])

    def test_initial_bearing_cardinals(self):
        self.assertAlmostEqual(
            initial_bearing_deg(0.0, 0.0, 0.0, 1.0), 0.0, places=6)
        self.assertAlmostEqual(
            initial_bearing_deg(0.0, 0.0, 1.0, 0.0), 90.0, places=6)
        from meridian.routing.engine import _bearing
        a, b = (-75.55, 39.75), (-75.52, 39.16)
        self.assertAlmostEqual(
            initial_bearing_deg(a[0], a[1], b[0], b[1]),
            _bearing(a, b), places=9)

    def test_haversine_batch_matches_rank(self):
        from meridian.search.rank import _haversine_m
        pairs = [
            [0.0, 0.0, 1.0, 0.0],
            [-75.55, 39.75, -75.52, 39.16],
        ]
        got = haversine_batch_m(pairs)
        for i, p in enumerate(pairs):
            self.assertAlmostEqual(
                got[i], _haversine_m(p[0], p[1], p[2], p[3]), places=9)

    def test_normalize_lon(self):
        self.assertEqual(normalize_lon(0.0), 0.0)
        self.assertEqual(normalize_lon(181.0), -179.0)
        self.assertEqual(normalize_lon(-181.0), 179.0)
        self.assertEqual(normalize_lon(540.0), 180.0)
        self.assertEqual(normalize_lon(-180.0), -180.0)
        self.assertEqual(normalize_lon(180.0), 180.0)

    def test_normalize_lon_rust_cli(self):
        import json
        import subprocess
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        bin_path = None
        for p in (
            root / "native/rust/meridian-geo/target/release/meridian-geo.exe",
            root / "native/rust/meridian-geo/target/release/meridian-geo",
            root / "native/rust/meridian-geo/target/debug/meridian-geo.exe",
            root / "native/rust/meridian-geo/target/debug/meridian-geo",
        ):
            if p.is_file():
                bin_path = p
                break
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        for lon in (0.0, 181.0, -181.0, 540.0, -180.0, 180.0):
            with self.subTest(lon=lon):
                proc = subprocess.run(
                    [str(bin_path), "normalize-lon", "--lon", str(lon)],
                    check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)["lon"]
                self.assertAlmostEqual(normalize_lon(lon), rust, places=12)


if __name__ == "__main__":
    unittest.main()
