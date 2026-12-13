"""Rust tile-bounds CLI vs region.subset.tile_bounds_deg."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.region.subset import tile_bounds_deg  # noqa: E402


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


class TileBoundsParityTest(unittest.TestCase):
    def test_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        cases = [(0, 0, 0), (1, 0, 0), (1, 1, 1), (8, 130, 80)]
        for z, x, y in cases:
            py = tile_bounds_deg(z, x, y)
            proc = subprocess.run(
                [str(bin_path), "tile-bounds",
                 "--zoom", str(z), "--x", str(x), "--y", str(y)],
                check=True, capture_output=True, text=True)
            rust = json.loads(proc.stdout)
            self.assertAlmostEqual(py[0], rust["west"], places=9, msg=(z, x, y))
            self.assertAlmostEqual(py[1], rust["south"], places=9, msg=(z, x, y))
            self.assertAlmostEqual(py[2], rust["east"], places=9, msg=(z, x, y))
            self.assertAlmostEqual(py[3], rust["north"], places=9, msg=(z, x, y))


if __name__ == "__main__":
    unittest.main()
