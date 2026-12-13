"""Rust engine-batch multi-op CLI smoke (facade over kernels)."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _geo_bin() -> Path | None:
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
    ):
        if p.is_file():
            return p
    return None


class EngineBatchCliTest(unittest.TestCase):
    def test_multi_op_batch(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo release binary not built")
        payload = {
            "ops": [
                {"op": "distances", "pairs": [[0, 0, 0, 0], [0, 0, 1, 0]]},
                {"op": "corridor_bbox", "coords": [[-10, 60], [10, 60]],
                 "max_step_m": 5000},
                {"op": "overlaps", "doc": [0, 0, 1, 1],
                 "boxes": [[1, 0.5, 2, 2]]},
                {"op": "filter_radius", "points": [[0, 0], [1, 0], [0.01, 0]],
                 "lon": 0, "lat": 0, "radius_m": 2000, "prefilter": True},
            ]
        }
        proc = subprocess.run(
            [str(bin_path), "engine-batch"],
            input=json.dumps(payload), check=True, capture_output=True, text=True)
        out = json.loads(proc.stdout)
        self.assertEqual(out["count"], 4)
        by_op = {r["op"]: r for r in out["results"]}
        self.assertEqual(by_op["distances"]["distances_m"][0], 0.0)
        self.assertGreater(by_op["distances"]["distances_m"][1], 100_000)
        self.assertGreater(by_op["corridor_bbox"]["max_lat"], 60.0)
        self.assertTrue(by_op["overlaps"]["overlaps"])
        self.assertEqual(by_op["filter_radius"]["indices"], [0, 2])


if __name__ == "__main__":
    unittest.main()
