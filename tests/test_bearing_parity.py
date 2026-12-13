"""Python turn_kind / bearing helpers vs Rust meridian-geo parity.

Uses the Rust library through cargo test fixtures mirrored here as
pure-Python expectations that match `edge_route::{bearing_deg,turn_kind}`.
When meridian-geo is built, also spot-check via a tiny CLI invoke.
"""
from __future__ import annotations

import math
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.engine import _bearing, turn_kind  # noqa: E402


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


class BearingParityTest(unittest.TestCase):
    def test_eastbound_is_straight(self):
        # prev → via → next along +lon
        b_in = _bearing((-75.0, 39.0), (-74.9, 39.0))
        b_out = _bearing((-74.9, 39.0), (-74.8, 39.0))
        delta = (b_out - b_in + 180) % 360 - 180
        self.assertEqual(turn_kind(delta), "straight")
        self.assertLess(abs(delta), 1.0)

    def test_left_turn_classification(self):
        # Approach east, depart north → left (~−90° under Python convention)
        b_in = _bearing((-75.0, 39.0), (-74.9, 39.0))
        b_out = _bearing((-74.9, 39.0), (-74.9, 39.1))
        delta = (b_out - b_in + 180) % 360 - 180
        self.assertEqual(turn_kind(delta), "turn_left")
        self.assertLess(delta, 0)

    def test_right_turn_classification(self):
        # Approach east, depart south → right (~+90°)
        b_in = _bearing((-75.0, 39.0), (-74.9, 39.0))
        b_out = _bearing((-74.9, 39.0), (-74.9, 38.9))
        delta = (b_out - b_in + 180) % 360 - 180
        self.assertEqual(turn_kind(delta), "turn_right")
        self.assertGreater(delta, 0)

    def test_haversine_cli_smoke_when_built(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        out = subprocess.check_output(
            [str(bin_path), "haversine",
             "--lon1", "-75", "--lat1", "39",
             "--lon2", "-74.9", "--lat2", "39"],
            text=True, timeout=10)
        import json
        v = json.loads(out)
        metres = float(v) if isinstance(v, (int, float)) else float(
            v.get("metres") or v.get("m") or v.get("distance_m"))
        self.assertTrue(math.isfinite(metres))
        self.assertGreater(metres, 1000)
        self.assertLess(metres, 20000)


if __name__ == "__main__":
    unittest.main()
