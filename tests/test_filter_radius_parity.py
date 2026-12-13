"""Python↔Rust filter_points_in_radius parity."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import filter_points_in_radius  # noqa: E402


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


class FilterRadiusParityTest(unittest.TestCase):
    def test_python_equator(self):
        pts = [[0.0, 0.0], [1.0, 0.0], [0.01, 0.0]]
        self.assertEqual(filter_points_in_radius(pts, 0.0, 0.0, 2_000.0), [0, 2])

    def test_prefilter_matches_exact(self):
        pts = [
            [0.0, 0.0], [1.0, 0.0], [0.01, 0.0],
            [175.0, 0.0], [-175.0, 0.0], [10.0, 10.0],
        ]
        for lon, lat, r in (
            (0.0, 0.0, 2_000.0),
            (179.5, 0.0, 200_000.0),
            (-75.53, 39.5, 50_000.0),
        ):
            with self.subTest(lon=lon, lat=lat, r=r):
                exact = filter_points_in_radius(pts, lon, lat, r)
                fast = filter_points_in_radius(pts, lon, lat, r, prefilter=True)
                self.assertEqual(exact, fast)

    def test_cli_matches(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        pts = [[-75.55, 39.75], [-75.52, 39.16], [-75.53, 39.50], [0.0, 0.0]]
        lon, lat, r = -75.53, 39.50, 50_000.0
        py = filter_points_in_radius(pts, lon, lat, r)
        proc = subprocess.run(
            [str(bin_path), "filter-radius",
             "--lon", str(lon), "--lat", str(lat), "--radius-m", str(r)],
            input=json.dumps(pts), check=True, capture_output=True, text=True)
        rust = json.loads(proc.stdout)
        self.assertEqual(py, rust["indices"])


if __name__ == "__main__":
    unittest.main()
