"""Antimeridian bbox split CLI parity (wrapping max_lon < min_lon)."""
from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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


class SplitBboxParityTest(unittest.TestCase):
    def test_wrapping_and_non_wrapping(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        proc = subprocess.run(
            [str(bin_path), "split-bbox",
             "--minx", "170", "--miny", "-10", "--maxx", "-170", "--maxy", "10"],
            check=True, capture_output=True, text=True)
        out = json.loads(proc.stdout)
        self.assertEqual(out["count"], 2)
        self.assertEqual(out["boxes"][0]["min_lon"], 170.0)
        self.assertEqual(out["boxes"][0]["max_lon"], 180.0)
        self.assertEqual(out["boxes"][1]["min_lon"], -180.0)
        self.assertEqual(out["boxes"][1]["max_lon"], -170.0)

        proc2 = subprocess.run(
            [str(bin_path), "split-bbox",
             "--minx", "-10", "--miny", "0", "--maxx", "10", "--maxy", "5"],
            check=True, capture_output=True, text=True)
        out2 = json.loads(proc2.stdout)
        self.assertEqual(out2["count"], 1)


if __name__ == "__main__":
    unittest.main()
