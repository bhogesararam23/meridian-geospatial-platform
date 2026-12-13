"""Python spherical destination vs Rust meridian-geo destination CLI."""
from __future__ import annotations

import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EARTH_RADIUS_M = 6_371_000.0


def _destination_py(lon: float, lat: float, bearing_deg: float,
                    distance_m: float) -> tuple[float, float]:
    """Spherical direct problem matching meridian_geo::destination_point."""
    delta = distance_m / EARTH_RADIUS_M
    theta = math.radians(bearing_deg)
    phi1 = math.radians(lat)
    lambda1 = math.radians(lon)
    sin_phi1, cos_phi1 = math.sin(phi1), math.cos(phi1)
    sin_delta, cos_delta = math.sin(delta), math.cos(delta)
    phi2 = math.asin(sin_phi1 * cos_delta + cos_phi1 * sin_delta * math.cos(theta))
    lambda2 = lambda1 + math.atan2(
        math.sin(theta) * sin_delta * cos_phi1,
        cos_delta - sin_phi1 * math.sin(phi2),
    )
    lon2 = math.degrees(lambda2)
    lon2 = ((lon2 + 180.0) % 360.0 + 360.0) % 360.0 - 180.0
    return lon2, math.degrees(phi2)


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
    (0.0, 0.0, 90.0, EARTH_RADIUS_M * math.radians(1.0)),
    (-75.55, 39.75, 165.0, 65_000.0),
    (8.54, 47.37, 0.0, 1_000.0),
    (-179.5, -10.0, 270.0, 50_000.0),
    (120.0, 30.0, 45.0, 0.0),
]


class DestinationParityTest(unittest.TestCase):
    def test_rust_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        for lon, lat, bearing, dist in CASES:
            with self.subTest(lon=lon, lat=lat, bearing=bearing, dist=dist):
                py_lon, py_lat = _destination_py(lon, lat, bearing, dist)
                proc = subprocess.run(
                    [str(bin_path), "destination",
                     "--lon", str(lon), "--lat", str(lat),
                     "--bearing", str(bearing), "--distance-m", str(dist)],
                    check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)
                self.assertAlmostEqual(py_lon, rust["lon"], places=9)
                self.assertAlmostEqual(py_lat, rust["lat"], places=9)


if __name__ == "__main__":
    unittest.main()
