"""Python↔Rust rhumb (loxodrome) parity."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import (  # noqa: E402
    rhumb_bearing_deg, rhumb_destination, rhumb_distance_m,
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


class RhumbParityTest(unittest.TestCase):
    def test_python_roundtrip_equator(self):
        lon2, lat2 = rhumb_destination(0.0, 0.0, 90.0, 50_000.0)
        self.assertAlmostEqual(lat2, 0.0, places=6)
        d = rhumb_distance_m(0.0, 0.0, lon2, lat2)
        self.assertAlmostEqual(d, 50_000.0, delta=1.0)
        b = rhumb_bearing_deg(0.0, 0.0, lon2, lat2)
        self.assertAlmostEqual(b, 90.0, delta=1e-4)

    def test_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        cases = [
            (0.0, 0.0, 90.0, 111_195.0),
            (-75.5, 39.7, 45.0, 25_000.0),
            (10.0, 65.0, 120.0, 80_000.0),
        ]
        for lon, lat, brg, dist in cases:
            py = rhumb_destination(lon, lat, brg, dist)
            proc = subprocess.run(
                [str(bin_path), "rhumb-destination",
                 "--lon", str(lon), "--lat", str(lat),
                 "--bearing", str(brg), "--distance-m", str(dist)],
                check=True, capture_output=True, text=True)
            rust = json.loads(proc.stdout)
            self.assertAlmostEqual(py[0], rust["lon"], places=6, msg=(lon, lat))
            self.assertAlmostEqual(py[1], rust["lat"], places=6, msg=(lon, lat))

            py_d = rhumb_distance_m(lon, lat, py[0], py[1])
            proc_d = subprocess.run(
                [str(bin_path), "rhumb-distance",
                 "--lon1", str(lon), "--lat1", str(lat),
                 "--lon2", str(py[0]), "--lat2", str(py[1])],
                check=True, capture_output=True, text=True)
            rust_d = json.loads(proc_d.stdout)["distance_m"]
            self.assertAlmostEqual(py_d, rust_d, delta=1e-3)


if __name__ == "__main__":
    unittest.main()
