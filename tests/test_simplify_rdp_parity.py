"""Shapely LineString.simplify(preserve_topology=False) vs Rust RDP CLI."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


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


class SimplifyRdpParityTest(unittest.TestCase):
    def test_colinear_and_spike_vs_shapely(self):
        try:
            from shapely.geometry import LineString
        except ImportError:
            self.skipTest("shapely not installed")
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")

        cases = [
            ([(0.0, 0.0), (1.0, 0.0), (2.0, 0.0)], 0.01),
            ([(0.0, 0.0), (1.0, 1.0), (2.0, 0.0)], 0.1),
            ([(0.0, 0.0), (1.0, 1.0), (2.0, 0.0)], 2.0),
            ([(0.0, 0.0), (0.5, 0.01), (1.0, 0.0), (1.5, -0.01),
              (2.0, 0.0)], 0.005),
            ([(0.0, 0.0), (0.5, 0.01), (1.0, 0.0), (1.5, -0.01),
              (2.0, 0.0)], 0.05),
        ]
        for coords, tol in cases:
            with self.subTest(tol=tol, n=len(coords)):
                py = list(LineString(coords).simplify(
                    tol, preserve_topology=False).coords)
                proc = subprocess.run(
                    [str(bin_path), "simplify-rdp", "--tol", str(tol)],
                    input=json.dumps(coords),
                    check=True, capture_output=True, text=True)
                rust = [tuple(p) for p in json.loads(proc.stdout)]
                self.assertEqual(len(rust), len(py), msg=(coords, tol, rust, py))
                for a, b in zip(rust, py, strict=False):
                    self.assertAlmostEqual(a[0], b[0], places=9)
                    self.assertAlmostEqual(a[1], b[1], places=9)


if __name__ == "__main__":
    unittest.main()
