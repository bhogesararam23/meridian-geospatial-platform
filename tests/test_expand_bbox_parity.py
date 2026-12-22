"""Python↔Rust expand-bbox CLI parity."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import expand_lonlat_bbox  # noqa: E402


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


class ExpandBboxParityTest(unittest.TestCase):
    def test_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        py = expand_lonlat_bbox(-1.0, 0.0, 1.0, 1.0, 5_000.0)
        proc = subprocess.run(
            [str(bin_path), "expand-bbox",
             "--minx", "-1", "--miny", "0", "--maxx", "1", "--maxy", "1",
             "--meters", "5000"],
            check=True, capture_output=True, text=True)
        rust = json.loads(proc.stdout)
        self.assertEqual(rust["count"], len(py))
        for pb, rb in zip(py, rust["boxes"], strict=False):
            self.assertAlmostEqual(pb[0], rb["min_lon"], places=6)
            self.assertAlmostEqual(pb[1], rb["min_lat"], places=6)
            self.assertAlmostEqual(pb[2], rb["max_lon"], places=6)
            self.assertAlmostEqual(pb[3], rb["max_lat"], places=6)


if __name__ == "__main__":
    unittest.main()
