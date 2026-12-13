"""Property-style geohash encode→decode containment vs Rust CLI."""
from __future__ import annotations

import json
import random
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


class GeohashRoundtripTest(unittest.TestCase):
    def test_random_points_stay_in_cell(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        rng = random.Random(42)
        for _ in range(40):
            lon = rng.uniform(-179.9, 179.9)
            lat = rng.uniform(-85.0, 85.0)
            p = rng.randint(4, 10)
            enc = subprocess.run(
                [str(bin_path), "geohash-encode",
                 "--lon", str(lon), "--lat", str(lat), "--precision", str(p)],
                check=True, capture_output=True, text=True)
            h = json.loads(enc.stdout)["geohash"]
            dec = subprocess.run(
                [str(bin_path), "geohash-decode", "--hash", h],
                check=True, capture_output=True, text=True)
            out = json.loads(dec.stdout)
            self.assertLessEqual(abs(out["lon"] - lon), out["lon_err"] + 1e-9)
            self.assertLessEqual(abs(out["lat"] - lat), out["lat_err"] + 1e-9)


if __name__ == "__main__":
    unittest.main()
