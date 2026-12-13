"""Python↔Rust Chamberlain–Duquette spherical ring area parity."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import spherical_ring_area_m2  # noqa: E402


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


RING = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0], [0.0, 0.0]]


class SphericalAreaParityTest(unittest.TestCase):
    def test_python_equator_quad_order(self):
        a = spherical_ring_area_m2(RING)
        expect = 111_195.0 ** 2
        self.assertGreater(a, 0)
        self.assertLess(abs(a - expect) / expect, 0.02)

    def test_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        py = spherical_ring_area_m2(RING)
        proc = subprocess.run(
            [str(bin_path), "spherical-ring-area"],
            input=json.dumps(RING), check=True, capture_output=True, text=True)
        rust = json.loads(proc.stdout)["area_m2"]
        self.assertAlmostEqual(py, rust, delta=1e-3)


if __name__ == "__main__":
    unittest.main()
