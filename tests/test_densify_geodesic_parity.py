"""Python↔Rust geodesic densify parity."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import densify_geodesic  # noqa: E402
from meridian.search.rank import _haversine_m  # noqa: E402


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


class DensifyGeodesicParityTest(unittest.TestCase):
    def test_python_caps_step(self):
        out = densify_geodesic([[0.0, 0.0], [1.0, 0.0]], 20_000.0)
        self.assertGreater(len(out), 2)
        for a, b in zip(out, out[1:], strict=False):
            self.assertLessEqual(_haversine_m(a[0], a[1], b[0], b[1]), 20_001.0)

    def test_property_many_steps(self):
        import random
        rng = random.Random(11)
        step = 35_000.0
        for _ in range(20):
            lon0 = rng.uniform(-170, 170)
            lat0 = rng.uniform(-60, 60)
            lon1 = lon0 + rng.uniform(-3, 3)
            lat1 = max(-85.0, min(85.0, lat0 + rng.uniform(-1, 1)))
            out = densify_geodesic([[lon0, lat0], [lon1, lat1]], step)
            for a, b in zip(out, out[1:], strict=False):
                self.assertLessEqual(
                    _haversine_m(a[0], a[1], b[0], b[1]), step + 1.0)

    def test_cli_matches_python_count(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        coords = [[0.0, 0.0], [1.0, 0.0], [1.0, 0.5]]
        step = 25_000.0
        py = densify_geodesic(coords, step)
        proc = subprocess.run(
            [str(bin_path), "densify-geodesic", "--max-step-m", str(step)],
            input=json.dumps(coords), check=True, capture_output=True, text=True)
        rust = json.loads(proc.stdout)
        self.assertEqual(rust["count"], len(py))
        for (plon, plat), r in zip(py, rust["coords"], strict=False):
            self.assertAlmostEqual(plon, r[0], places=6)
            self.assertAlmostEqual(plat, r[1], places=6)


if __name__ == "__main__":
    unittest.main()
