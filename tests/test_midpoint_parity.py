"""Python spherical midpoint vs Rust meridian-geo midpoint CLI."""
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


def _haversine_m(lon1, lat1, lon2, lat2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = (math.sin(dp / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2)
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def _bearing(lon1, lat1, lon2, lat2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = (math.cos(p1) * math.sin(p2)
         - math.sin(p1) * math.cos(p2) * math.cos(dl))
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def _destination(lon, lat, bearing_deg, distance_m):
    delta = distance_m / EARTH_RADIUS_M
    theta = math.radians(bearing_deg)
    phi1 = math.radians(lat)
    lambda1 = math.radians(lon)
    phi2 = math.asin(
        math.sin(phi1) * math.cos(delta)
        + math.cos(phi1) * math.sin(delta) * math.cos(theta))
    lambda2 = lambda1 + math.atan2(
        math.sin(theta) * math.sin(delta) * math.cos(phi1),
        math.cos(delta) - math.sin(phi1) * math.sin(phi2))
    lon2 = math.degrees(lambda2)
    lon2 = ((lon2 + 180.0) % 360.0 + 360.0) % 360.0 - 180.0
    return lon2, math.degrees(phi2)


def _midpoint_py(lon1, lat1, lon2, lat2):
    dist = _haversine_m(lon1, lat1, lon2, lat2)
    if dist == 0.0:
        return lon1, lat1
    return _destination(lon1, lat1, _bearing(lon1, lat1, lon2, lat2), dist / 2.0)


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
    def test_rust_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        for lon1, lat1, lon2, lat2 in CASES:
            with self.subTest(a=(lon1, lat1), b=(lon2, lat2)):
                py_lon, py_lat = _midpoint_py(lon1, lat1, lon2, lat2)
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
