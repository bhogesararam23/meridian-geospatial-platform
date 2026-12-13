"""Python cross/along-track vs Rust meridian-geo cross-track CLI."""
from __future__ import annotations

import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.rank import _haversine_m  # noqa: E402
from meridian.routing.engine import _bearing  # noqa: E402

R = 6_371_000.0


def _cross_track_m(a, b, p) -> float:
    d13 = _haversine_m(a[0], a[1], p[0], p[1]) / R
    b13 = math.radians(_bearing(a, p))
    b12 = math.radians(_bearing(a, b))
    return math.sin(d13) * math.sin(b13 - b12) * R


def _along_track_m(a, b, p) -> float:
    d13 = _haversine_m(a[0], a[1], p[0], p[1]) / R
    xt = _cross_track_m(a, b, p) / R
    cos_xt = max(-1.0, min(1.0, math.cos(xt)))
    inner = max(-1.0, min(1.0, math.cos(d13) / cos_xt))
    return math.acos(inner) * R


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
    ((0.0, 0.0), (10.0, 0.0), (5.0, 0.0)),
    ((0.0, 0.0), (10.0, 0.0), (5.0, 1.0)),
    ((-75.55, 39.75), (-75.52, 39.16), (-75.53, 39.50)),
]


class CrossTrackParityTest(unittest.TestCase):
    def test_rust_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        for a, b, p in CASES:
            with self.subTest(a=a, b=b, p=p):
                py_xt = _cross_track_m(a, b, p)
                py_at = _along_track_m(a, b, p)
                proc = subprocess.run(
                    [str(bin_path), "cross-track",
                     "--lon-a", str(a[0]), "--lat-a", str(a[1]),
                     "--lon-b", str(b[0]), "--lat-b", str(b[1]),
                     "--lon-p", str(p[0]), "--lat-p", str(p[1])],
                    check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)
                self.assertAlmostEqual(py_xt, rust["cross_track_m"], places=6)
                self.assertAlmostEqual(py_at, rust["along_track_m"], places=6)


if __name__ == "__main__":
    unittest.main()
