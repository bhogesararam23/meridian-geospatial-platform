#!/usr/bin/env python3
"""Parity: Rust edge-route CLI vs simple Python mid-edge distance model."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _binary() -> Path | None:
    env = os.environ.get("MERIDIAN_GEO_BIN")
    if env and Path(env).is_file():
        return Path(env)
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo",
    ):
        if p.is_file():
            return p
    return None


def _py_same_edge(length, f0, f1):
    return length * abs(f1 - f0)


class CarSpeedParityTest(unittest.TestCase):
    def test_car_speeds_match_python_costing(self):
        """Documented table parity — no binary required."""
        from meridian.routing.costing import CAR_SPEEDS, CAR_DEFAULT_SPEED, edge_speed_kmh
        rust_table = {
            "S1100": 105.0, "S1200": 90.0, "S1400": 55.0, "S1500": 45.0,
            "S1630": 60.0, "S1640": 40.0, "S1710": 30.0,
        }
        self.assertEqual(rust_table, CAR_SPEEDS)
        self.assertEqual(40.0, CAR_DEFAULT_SPEED)
        self.assertEqual(edge_speed_kmh("car", "S1400", None), 55.0)
        self.assertEqual(edge_speed_kmh("car", "S1400", 30.0), 30.0)


@unittest.skipUnless(_binary() is not None, "meridian-geo binary not built")
class EdgeRouteParityTest(unittest.TestCase):
    def test_same_edge_and_two_edge(self):
        bin = str(_binary())
        payload = {
            "nodes": 3,
            "edges": [
                {"id": 10, "from": 0, "to": 1, "length_m": 100.0, "oneway": "no"},
                {"id": 11, "from": 1, "to": 2, "length_m": 100.0, "oneway": "no"},
            ],
            "start_edge": 0,
            "start_frac": 0.2,
            "goal_edge": 0,
            "goal_frac": 0.7,
        }
        out = json.loads(subprocess.check_output(
            [bin, "edge-route"], input=json.dumps(payload).encode()))
        self.assertTrue(out["ok"])
        self.assertAlmostEqual(out["cost"], _py_same_edge(100, 0.2, 0.7), places=6)

        payload.update({
            "start_frac": 0.5, "goal_edge": 1, "goal_frac": 0.5,
        })
        out = json.loads(subprocess.check_output(
            [bin, "edge-route"], input=json.dumps(payload).encode()))
        self.assertTrue(out["ok"])
        self.assertAlmostEqual(out["cost"], 100.0, places=5)
        self.assertEqual(out["path"], [10, 11])


if __name__ == "__main__":
    unittest.main()
