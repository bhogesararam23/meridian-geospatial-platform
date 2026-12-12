#!/usr/bin/env python3
"""Cross-language haversine parity: Python rank._haversine_m vs Rust CLI.

Skips when the release binary (or debug) is not built. Build with:
  cargo build --release --manifest-path native/rust/meridian-geo/Cargo.toml
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.search.rank import _haversine_m  # noqa: E402

PAIRS = [
    (-75.55, 39.75, -75.52, 39.16),   # Wilmington → Dover-ish
    (-75.5, 39.7, -75.5, 39.7),       # zero
    (0.0, 0.0, 1.0, 0.0),
    (139.6917, 35.6895, 135.5023, 34.6937),  # Tokyo → Osaka-ish
    (-180.0, 0.0, 180.0, 0.0),
]


def _binary() -> Path | None:
    env = os.environ.get("MERIDIAN_GEO_BIN")
    if env:
        p = Path(env)
        return p if p.is_file() else None
    release = ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe"
    debug = ROOT / "native/rust/meridian-geo/target/debug/meridian-geo.exe"
    # non-Windows
    if os.name != "nt":
        release = ROOT / "native/rust/meridian-geo/target/release/meridian-geo"
        debug = ROOT / "native/rust/meridian-geo/target/debug/meridian-geo"
    if release.is_file():
        return release
    if debug.is_file():
        return debug
    return None


@unittest.skipUnless(_binary() is not None, "meridian-geo binary not built")
class MeridianGeoParityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bin = str(_binary())

    def test_scalar_parity(self):
        for lon1, lat1, lon2, lat2 in PAIRS:
            py = _haversine_m(lon1, lat1, lon2, lat2)
            out = subprocess.check_output(
                [self.bin, "haversine",
                 "--lon1", str(lon1), "--lat1", str(lat1),
                 "--lon2", str(lon2), "--lat2", str(lat2)],
                text=True).strip()
            rust = float(out)
            self.assertTrue(math.isfinite(rust))
            # allow tiny float path differences
            self.assertAlmostEqual(py, rust, delta=1e-6,
                                   msg=f"pair={(lon1, lat1, lon2, lat2)}")

    def test_batch_parity(self):
        payload = json.dumps([list(p) for p in PAIRS])
        out = subprocess.check_output(
            [self.bin, "haversine-batch"],
            input=payload, text=True).strip()
        rust = json.loads(out)
        self.assertEqual(len(rust), len(PAIRS))
        for p, r, pair in zip(
                (_haversine_m(*x) for x in PAIRS), rust, PAIRS):
            self.assertAlmostEqual(p, r, delta=1e-6, msg=f"pair={pair}")


if __name__ == "__main__":
    unittest.main()
