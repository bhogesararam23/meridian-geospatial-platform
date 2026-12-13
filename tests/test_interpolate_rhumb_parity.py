"""Python interpolate_rhumb vs Rust meridian-geo CLI."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import interpolate_rhumb  # noqa: E402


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


class InterpolateRhumbParityTest(unittest.TestCase):
    def test_mid_east(self):
        lon, lat = interpolate_rhumb(0.0, 45.0, 2.0, 45.0, 0.5)
        self.assertAlmostEqual(lon, 1.0, places=5)
        self.assertAlmostEqual(lat, 45.0, places=5)

    def test_rust_cli_parity(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        cases = [
            (0.0, 45.0, 2.0, 45.0, 0.5),
            (-75.55, 39.75, -75.52, 39.16, 0.25),
        ]
        for lon1, lat1, lon2, lat2, frac in cases:
            with self.subTest(frac=frac):
                py = interpolate_rhumb(lon1, lat1, lon2, lat2, frac)
                proc = subprocess.run(
                    [str(bin_path), "interpolate-rhumb",
                     "--lon1", str(lon1), "--lat1", str(lat1),
                     "--lon2", str(lon2), "--lat2", str(lat2),
                     "--fraction", str(frac)],
                    check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)
                self.assertAlmostEqual(py[0], rust["lon"], places=6)
                self.assertAlmostEqual(py[1], rust["lat"], places=6)


if __name__ == "__main__":
    unittest.main()
