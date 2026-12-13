#!/usr/bin/env python3
"""Python shoelace vs Rust ring-area CLI."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _geo_bin() -> str | None:
    p = os.environ.get("MERIDIAN_GEO_BIN")
    if p:
        return p
    for cand in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
    ):
        if cand.is_file():
            return str(cand)
    return None


def py_signed_area(ring: list[list[float]]) -> float:
    if len(ring) < 3:
        return 0.0
    pts = ring[:-1] if ring[0] == ring[-1] else ring
    a = 0.0
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        a += pts[i][0] * pts[j][1] - pts[j][0] * pts[i][1]
    return a / 2.0


@unittest.skipUnless(_geo_bin(), "meridian-geo release binary not built")
class RingAreaParityTest(unittest.TestCase):
    def test_unit_square(self):
        ring = [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]
        py = py_signed_area(ring)
        raw = subprocess.check_output(
            [_geo_bin(), "ring-area"],
            input=json.dumps(ring).encode(),
        )
        rust = json.loads(raw)["signed_area"]
        self.assertAlmostEqual(py, rust, places=9)
        self.assertGreater(py, 0)


if __name__ == "__main__":
    unittest.main()
