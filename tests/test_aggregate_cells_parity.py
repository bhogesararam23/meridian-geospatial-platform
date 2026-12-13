"""Rust aggregate-cells CLI vs Python coverage.tile_xy math."""
from __future__ import annotations

import json
import math
import subprocess
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MAX_LAT = 85.0511287798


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


def _tile_xy(lon: float, lat: float, zoom: int) -> tuple[int, int]:
    n = 2 ** zoom
    lon = max(-180.0, min(180.0, lon))
    lat = max(-MAX_LAT, min(MAX_LAT, lat))
    x = int(math.floor((lon + 180.0) / 360.0 * n))
    r = math.radians(lat)
    y = int(math.floor(
        (1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi) / 2.0 * n))
    return max(0, min(n - 1, x)), max(0, min(n - 1, y))


def _aggregate_py(points, zoom):
    cells = Counter()
    oor = 0
    for lon, lat in points:
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            oor += 1
            continue
        if abs(lat) > MAX_LAT:
            oor += 1
            continue
        cells[_tile_xy(lon, lat, zoom)] += 1
    return cells, oor


class AggregateCellsParityTest(unittest.TestCase):
    def test_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        pts = [
            [8.54, 47.37],
            [8.541, 47.371],
            [-75.5, 39.7],
            [0.0, 89.0],  # OOR
        ]
        zoom = 8
        py_cells, py_oor = _aggregate_py([(p[0], p[1]) for p in pts], zoom)
        proc = subprocess.run(
            [str(bin_path), "aggregate-cells", "--zoom", str(zoom)],
            input=json.dumps(pts), check=True, capture_output=True, text=True)
        out = json.loads(proc.stdout)
        self.assertEqual(out["out_of_range"], py_oor)
        rust = {(c["x"], c["y"]): c["count"] for c in out["cells"]}
        self.assertEqual(rust, dict(py_cells))
        self.assertEqual(out["features_binned"], sum(py_cells.values()))


if __name__ == "__main__":
    unittest.main()
