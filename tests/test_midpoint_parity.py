"""Python geodesic_midpoint vs Rust meridian-geo midpoint CLI."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import (  # noqa: E402
    geodesic_midpoint, interpolate_geodesic,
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


CASES = [
    (0.0, 0.0, 2.0, 0.0),
    (-75.55, 39.75, -75.52, 39.16),
    (8.54, 47.37, 8.55, 47.38),
    (-179.0, 0.0, 179.0, 0.0),
]


class MidpointParityTest(unittest.TestCase):
    def test_matches_interpolate_half(self):
        for lon1, lat1, lon2, lat2 in CASES:
            with self.subTest(a=(lon1, lat1), b=(lon2, lat2)):
                mid = geodesic_midpoint(lon1, lat1, lon2, lat2)
                half = interpolate_geodesic(lon1, lat1, lon2, lat2, 0.5)
                self.assertAlmostEqual(mid[0], half[0], places=9)
                self.assertAlmostEqual(mid[1], half[1], places=9)

    def test_rust_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        for lon1, lat1, lon2, lat2 in CASES:
            with self.subTest(a=(lon1, lat1), b=(lon2, lat2)):
                py_lon, py_lat = geodesic_midpoint(lon1, lat1, lon2, lat2)
                proc = subprocess.run(
                    [str(bin_path), "midpoint",
                     "--lon1", str(lon1), "--lat1", str(lat1),
                     "--lon2", str(lon2), "--lat2", str(lat2)],
                    check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)
                self.assertAlmostEqual(py_lon, rust["lon"], places=9)
                self.assertAlmostEqual(py_lat, rust["lat"], places=9)


if __name__ == "__main__":
    unittest.main()
