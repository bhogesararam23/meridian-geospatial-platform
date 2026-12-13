"""Python cross/along-track vs Rust meridian-geo cross-track CLI."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import (  # noqa: E402
    along_track_m, closest_on_segment, cross_track_m,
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


CASES = [
    ((0.0, 0.0), (10.0, 0.0), (5.0, 0.0)),
    ((0.0, 0.0), (10.0, 0.0), (5.0, 1.0)),
    ((-75.55, 39.75), (-75.52, 39.16), (-75.53, 39.50)),
]


class CrossTrackParityTest(unittest.TestCase):
    def test_on_path_zero_xt(self):
        xt = cross_track_m(0.0, 0.0, 10.0, 0.0, 5.0, 0.0)
        self.assertAlmostEqual(xt, 0.0, places=6)

    def test_closest_on_segment_endpoint(self):
        lon, lat = closest_on_segment(0.0, 0.0, 1.0, 0.0, -1.0, 0.0)
        self.assertAlmostEqual(lon, 0.0, places=6)
        self.assertAlmostEqual(lat, 0.0, places=6)

    def test_rust_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        for a, b, p in CASES:
            with self.subTest(a=a, b=b, p=p):
                py_xt = cross_track_m(a[0], a[1], b[0], b[1], p[0], p[1])
                py_at = along_track_m(a[0], a[1], b[0], b[1], p[0], p[1])
                py_c = closest_on_segment(a[0], a[1], b[0], b[1], p[0], p[1])
                proc = subprocess.run(
                    [str(bin_path), "cross-track",
                     "--lon-a", str(a[0]), "--lat-a", str(a[1]),
                     "--lon-b", str(b[0]), "--lat-b", str(b[1]),
                     "--lon-p", str(p[0]), "--lat-p", str(p[1])],
                    check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)
                self.assertAlmostEqual(py_xt, rust["cross_track_m"], places=6)
                self.assertAlmostEqual(py_at, rust["along_track_m"], places=6)
                self.assertAlmostEqual(py_c[0], rust["closest"]["lon"], places=6)
                self.assertAlmostEqual(py_c[1], rust["closest"]["lat"], places=6)


if __name__ == "__main__":
    unittest.main()
