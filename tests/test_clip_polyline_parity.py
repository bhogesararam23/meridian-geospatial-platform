"""Shapely LineString∩box vs Rust clip-polyline (AABB Liang–Barsky)."""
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


def _flatten_shapely(geom):
    from shapely.geometry import GeometryCollection, LineString, MultiLineString

    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, LineString):
        return [list(geom.coords)]
    if isinstance(geom, MultiLineString):
        return [list(g.coords) for g in geom.geoms]
    if isinstance(geom, GeometryCollection):
        out = []
        for g in geom.geoms:
            out.extend(_flatten_shapely(g))
        return out
    return []


class ClipPolylineParityTest(unittest.TestCase):
    def test_horizontal_crossing_and_inside(self):
        try:
            from shapely.geometry import LineString, box
        except ImportError:
            self.skipTest("shapely not installed")
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")

        cases = [
            ([( -1.0, 0.5), (2.0, 0.5)], (0.0, 0.0, 1.0, 1.0)),
            ([(0.2, 0.2), (0.8, 0.8)], (0.0, 0.0, 1.0, 1.0)),
            ([(2.0, 2.0), (3.0, 3.0)], (0.0, 0.0, 1.0, 1.0)),
        ]
        for coords, (minx, miny, maxx, maxy) in cases:
            with self.subTest(coords=coords):
                py = _flatten_shapely(
                    LineString(coords).intersection(box(minx, miny, maxx, maxy)))
                proc = subprocess.run(
                    [str(bin_path), "clip-polyline",
                     "--minx", str(minx), "--miny", str(miny),
                     "--maxx", str(maxx), "--maxy", str(maxy)],
                    input=json.dumps(coords),
                    check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)
                self.assertEqual(len(rust), len(py), msg=(rust, py))
                for a, b in zip(rust, py, strict=False):
                    self.assertEqual(len(a), len(b))
                    for (rx, ry), (px, py_) in zip(a, b, strict=False):
                        self.assertAlmostEqual(rx, px, places=9)
                        self.assertAlmostEqual(ry, py_, places=9)


if __name__ == "__main__":
    unittest.main()
