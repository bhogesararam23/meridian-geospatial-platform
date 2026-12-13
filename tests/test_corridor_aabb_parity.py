"""Python corridor_aabb_geodesic vs Rust corridor-aabb CLI."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import (  # noqa: E402
    coords_aabb, corridor_aabb_geodesic,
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


class CorridorAabbParityTest(unittest.TestCase):
    def test_empty_none(self):
        self.assertIsNone(corridor_aabb_geodesic([], 1000.0))

    def test_gc_bulge_vs_endpoints(self):
        coords = [[-10.0, 60.0], [10.0, 60.0]]
        ep = coords_aabb(coords)
        cor = corridor_aabb_geodesic(coords, 5_000.0)
        self.assertIsNotNone(ep)
        self.assertIsNotNone(cor)
        # Constant-lat chord: GC bulges poleward (max_lat rises).
        self.assertGreater(cor[3], ep[3] + 1e-4)

    def test_rust_cli_parity(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        coords = [[-10.0, 60.0], [10.0, 60.0], [10.0, 61.0]]
        step = 8_000.0
        py = corridor_aabb_geodesic(coords, step)
        proc = subprocess.run(
            [str(bin_path), "corridor-aabb", "--max-step-m", str(step)],
            input=json.dumps(coords), check=True, capture_output=True, text=True)
        rust = json.loads(proc.stdout)
        self.assertAlmostEqual(rust["min_lon"], py[0], places=6)
        self.assertAlmostEqual(rust["min_lat"], py[1], places=6)
        self.assertAlmostEqual(rust["max_lon"], py[2], places=6)
        self.assertAlmostEqual(rust["max_lat"], py[3], places=6)


if __name__ == "__main__":
    unittest.main()
