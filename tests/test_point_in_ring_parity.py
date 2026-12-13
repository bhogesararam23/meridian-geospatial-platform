"""Python even-odd PIP vs Rust meridian-geo point-in-ring CLI."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _point_in_ring_py(x: float, y: float, ring: list[list[float]]) -> bool:
    """Even-odd ray casting with half-open vertex rule (matches Rust)."""
    if len(ring) < 3:
        return False
    n = len(ring) - 1 if ring[0] == ring[-1] and len(ring) > 1 else len(ring)
    if n < 3:
        return False
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        crosses = ((yi > y) != (yj > y)) and (
            x < (xj - xi) * (y - yi) / (yj - yi) + xi
        )
        if crosses:
            inside = not inside
        j = i
    return inside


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


SQUARE = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0], [0.0, 0.0]]
CASES = [
    (0.5, 0.5, SQUARE, True),
    (1.5, 0.5, SQUARE, False),
    (-0.1, 0.5, SQUARE, False),
    (0.25, 0.75, SQUARE, True),
]


class PointInRingParityTest(unittest.TestCase):
    def test_python_reference(self):
        for x, y, ring, expect in CASES:
            with self.subTest(x=x, y=y):
                self.assertEqual(_point_in_ring_py(x, y, ring), expect)

    def test_rust_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        for x, y, ring, expect in CASES:
            with self.subTest(x=x, y=y):
                py = _point_in_ring_py(x, y, ring)
                self.assertEqual(py, expect)
                proc = subprocess.run(
                    [str(bin_path), "point-in-ring", "--x", str(x), "--y", str(y)],
                    input=json.dumps(ring),
                    check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)
                self.assertEqual(py, rust["inside"])
                self.assertEqual(rust["even_odd"], rust["winding"],
                                 "simple ring: even-odd and winding must agree")


if __name__ == "__main__":
    unittest.main()
