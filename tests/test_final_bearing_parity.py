"""Python final_bearing_deg vs Rust meridian-geo final-bearing CLI."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import (  # noqa: E402
    final_bearing_deg, initial_bearing_deg,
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


class FinalBearingParityTest(unittest.TestCase):
    def test_equator_east_arrival_is_east(self):
        # Travelling due east: arrival bearing also ~90°.
        self.assertAlmostEqual(
            final_bearing_deg(0.0, 0.0, 1.0, 0.0), 90.0, places=6)

    def test_relation_to_reverse_initial(self):
        a, b = (-75.55, 39.75), (-75.52, 39.16)
        fb = final_bearing_deg(a[0], a[1], b[0], b[1])
        rev = initial_bearing_deg(b[0], b[1], a[0], a[1])
        self.assertAlmostEqual(fb, (rev + 180.0) % 360.0, places=9)

    def test_rust_cli_parity(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        cases = [
            (0.0, 0.0, 1.0, 0.0),
            (-75.55, 39.75, -75.52, 39.16),
            (10.0, 65.0, 11.0, 65.5),
        ]
        for lon1, lat1, lon2, lat2 in cases:
            with self.subTest(lon1=lon1, lat1=lat1):
                py = final_bearing_deg(lon1, lat1, lon2, lat2)
                proc = subprocess.run(
                    [str(bin_path), "final-bearing",
                     "--lon1", str(lon1), "--lat1", str(lat1),
                     "--lon2", str(lon2), "--lat2", str(lat2)],
                    check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)
                self.assertAlmostEqual(py, rust["bearing_deg"], places=6)


if __name__ == "__main__":
    unittest.main()
