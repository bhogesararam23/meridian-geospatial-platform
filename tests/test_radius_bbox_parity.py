"""Python bboxutil.radius_bbox vs Rust meridian-geo radius-bbox CLI."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import radius_bbox  # noqa: E402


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
    (0.0, 0.0, 1000.0),
    (-75.55, 39.75, 50_000.0),
    (179.9, 0.0, 50_000.0),
    (10.0, 89.99, 100_000.0),
    (30.0, -89.0, 100_000.0),
    (8.54, 47.37, 0.0),
]


class RadiusBboxParityTest(unittest.TestCase):
    def test_rust_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        for lon, lat, r in CASES:
            with self.subTest(lon=lon, lat=lat, r=r):
                py = radius_bbox(lon, lat, r)
                proc = subprocess.run(
                    [str(bin_path), "radius-bbox",
                     "--lon", str(lon), "--lat", str(lat),
                     "--radius-m", str(r)],
                    check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)
                self.assertAlmostEqual(py[0], rust["min_lon"], places=9)
                self.assertAlmostEqual(py[1], rust["min_lat"], places=9)
                self.assertAlmostEqual(py[2], rust["max_lon"], places=9)
                self.assertAlmostEqual(py[3], rust["max_lat"], places=9)


if __name__ == "__main__":
    unittest.main()
