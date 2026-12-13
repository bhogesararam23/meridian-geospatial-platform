"""Known geohash vectors vs Rust meridian-geo CLI (research kernel)."""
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


class GeohashParityTest(unittest.TestCase):
    def test_wikipedia_vector(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        proc = subprocess.run(
            [str(bin_path), "geohash-encode",
             "--lon", "10.40744", "--lat", "57.64911", "--precision", "11"],
            check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(proc.stdout)["geohash"], "u4pruydqqvj")
        dec = subprocess.run(
            [str(bin_path), "geohash-decode", "--hash", "u4pruydqqvj"],
            check=True, capture_output=True, text=True)
        out = json.loads(dec.stdout)
        self.assertAlmostEqual(out["lon"], 10.40744, places=4)
        self.assertAlmostEqual(out["lat"], 57.64911, places=4)


if __name__ == "__main__":
    unittest.main()
