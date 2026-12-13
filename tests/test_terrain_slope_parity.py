"""Numpy Horn slope vs Rust terrain-slope CLI (finite elevations)."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.terrain import NODATA, compute_block  # noqa: E402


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


class TerrainSlopeParityTest(unittest.TestCase):
    def test_ramp_matches_numpy(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        h = w = 7
        # East-rising ramp: z = x (column index).
        elev = np.fromfunction(lambda r, c: c.astype(np.float64), (h, w))
        py = compute_block(elev, None, 1.0, 1.0, "slope")
        flat = elev.reshape(-1).tolist()
        proc = subprocess.run(
            [str(bin_path), "terrain-slope",
             "--h", str(h), "--w", str(w), "--csx", "1", "--csy", "1"],
            input=json.dumps(flat),
            check=True, capture_output=True, text=True)
        rust = np.array(json.loads(proc.stdout)["slope_deg"], dtype=np.float32)
        rust = rust.reshape(h, w)
        for r in range(1, h - 1):
            for c in range(1, w - 1):
                self.assertAlmostEqual(
                    float(py[r, c]), float(rust[r, c]), places=5,
                    msg=(r, c))
        self.assertEqual(float(rust[0, 0]), NODATA)

    def test_aspect_matches_numpy(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        h = w = 7
        elev = np.fromfunction(lambda r, c: c.astype(np.float64), (h, w))
        py = compute_block(elev, None, 1.0, 1.0, "aspect")
        flat = elev.reshape(-1).tolist()
        proc = subprocess.run(
            [str(bin_path), "terrain-aspect",
             "--h", str(h), "--w", str(w), "--csx", "1", "--csy", "1"],
            input=json.dumps(flat),
            check=True, capture_output=True, text=True)
        rust = np.array(json.loads(proc.stdout)["aspect_deg"], dtype=np.float32)
        rust = rust.reshape(h, w)
        for r in range(1, h - 1):
            for c in range(1, w - 1):
                self.assertAlmostEqual(
                    float(py[r, c]), float(rust[r, c]), places=4,
                    msg=(r, c))

    def test_hillshade_matches_numpy(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        h = w = 7
        elev = np.fromfunction(lambda r, c: c.astype(np.float64), (h, w))
        py = compute_block(elev, None, 1.0, 1.0, "hillshade",
                           azimuth=315.0, altitude=45.0)
        flat = elev.reshape(-1).tolist()
        proc = subprocess.run(
            [str(bin_path), "terrain-hillshade",
             "--h", str(h), "--w", str(w), "--csx", "1", "--csy", "1",
             "--azimuth", "315", "--altitude", "45"],
            input=json.dumps(flat),
            check=True, capture_output=True, text=True)
        rust = np.array(json.loads(proc.stdout)["hillshade"], dtype=np.float32)
        rust = rust.reshape(h, w)
        for r in range(1, h - 1):
            for c in range(1, w - 1):
                self.assertAlmostEqual(
                    float(py[r, c]), float(rust[r, c]), places=5,
                    msg=(r, c))


if __name__ == "__main__":
    unittest.main()
