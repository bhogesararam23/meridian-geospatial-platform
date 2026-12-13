"""Python coverage tile math vs Rust meridian-geo webmerc_tile_xy CLI."""
from __future__ import annotations

import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.coverage import MAX_LAT  # noqa: E402


def _tile(lon, lat, z):
    n = 2 ** z
    lon = max(-180.0, min(180.0, lon))
    lat = max(-MAX_LAT, min(MAX_LAT, lat))
    x = int(min(n - 1, max(0, math.floor((lon + 180) / 360 * n))))
    r = math.radians(lat)
    y = int(min(n - 1, max(0, math.floor(
        (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * n))))
    return x, y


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
    (8.54, 47.37, 8),
    (-75.5, 39.7, 7),
    (0.0, 0.0, 4),
    (179.9, -85.0, 6),
    (0.0, 89.0, 1),
]


class WebmercTileParityTest(unittest.TestCase):
    def test_python_self_consistency(self):
        self.assertEqual(_tile(8.54, 47.37, 8), _tile(8.541, 47.371, 8))

    def test_rust_cli_parity(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        for lon, lat, z in CASES:
            px, py = _tile(lon, lat, z)
            proc = subprocess.run(
                [str(bin_path), "tile-xy",
                 "--lon", str(lon), "--lat", str(lat), "--zoom", str(z)],
                check=True, capture_output=True, text=True)
            out = json.loads(proc.stdout)
            self.assertEqual(out["x"], px, msg=(lon, lat, z))
            self.assertEqual(out["y"], py, msg=(lon, lat, z))
            self.assertEqual(out["z"], z)


if __name__ == "__main__":
    unittest.main()
