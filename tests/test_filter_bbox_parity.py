"""Python inclusive AABB filter vs Rust filter-bbox CLI."""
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


def _py_filter(pts, minx, miny, maxx, maxy):
    out = []
    for i, (lon, lat) in enumerate(pts):
        if minx <= lon <= maxx and miny <= lat <= maxy:
            out.append(i)
    return out


class FilterBboxParityTest(unittest.TestCase):
    def test_inclusive_edges(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        pts = [[0.0, 0.0], [1.0, 0.5], [1.0001, 0.0], [-0.5, 0.5], [0.5, 0.5]]
        minx, miny, maxx, maxy = 0.0, 0.0, 1.0, 1.0
        expect = _py_filter(pts, minx, miny, maxx, maxy)
        proc = subprocess.run(
            [str(bin_path), "filter-bbox",
             "--minx", str(minx), "--miny", str(miny),
             "--maxx", str(maxx), "--maxy", str(maxy)],
            input=json.dumps(pts),
            check=True, capture_output=True, text=True)
        got = json.loads(proc.stdout)["indices"]
        self.assertEqual(got, expect)


if __name__ == "__main__":
    unittest.main()
