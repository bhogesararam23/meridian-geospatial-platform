"""Python haversine sums vs Rust polyline-length CLI (both Earth radii)."""
from __future__ import annotations

import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.network import path_length_m  # noqa: E402
from meridian.search.rank import _haversine_m  # noqa: E402


def _length_search(coords):
    if len(coords) < 2:
        return 0.0
    return sum(
        _haversine_m(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1])
        for i in range(len(coords) - 1))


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
    [[0.0, 0.0], [1.0, 0.0]],
    [[-75.55, 39.75], [-75.52, 39.16], [-75.50, 39.10]],
    [[8.54, 47.37]],
    [],
]


class PolylineLengthParityTest(unittest.TestCase):
    def test_search_radius_default(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        for coords in CASES:
            with self.subTest(n=len(coords)):
                py = _length_search(coords)
                proc = subprocess.run(
                    [str(bin_path), "polyline-length"],
                    input=json.dumps(coords),
                    check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)
                self.assertAlmostEqual(py, rust["length_m"], places=6)
                self.assertAlmostEqual(rust["earth_radius_m"], 6_371_000.0)

    def test_routing_radius_flag(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        for coords in CASES:
            with self.subTest(n=len(coords)):
                py = path_length_m([tuple(c) for c in coords])
                proc = subprocess.run(
                    [str(bin_path), "polyline-length", "--routing"],
                    input=json.dumps(coords),
                    check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)
                self.assertAlmostEqual(py, rust["length_m"], places=6)
                self.assertAlmostEqual(rust["earth_radius_m"], 6_371_008.8)

    def test_radii_differ_materially_on_degree_arc(self):
        # Documented dual-radius: ~0.15 m on a 1° equator arc.
        a = _length_search([[0.0, 0.0], [1.0, 0.0]])
        b = path_length_m([(0.0, 0.0), (1.0, 0.0)])
        self.assertGreater(abs(a - b), 0.1)
        self.assertLess(abs(a - b), 0.2)


if __name__ == "__main__":
    unittest.main()
