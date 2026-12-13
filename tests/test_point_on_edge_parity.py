"""Rust point-on-edge / PIP classify CLI parity fixtures."""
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


RING = [[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0], [0.0, 0.0]]


class PointOnEdgeParityTest(unittest.TestCase):
    def test_mid_edge_and_interior(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        ring = json.dumps(RING)
        on = subprocess.run(
            [str(bin_path), "point-on-edge", "--x", "5", "--y", "0"],
            input=ring, check=True, capture_output=True, text=True)
        self.assertTrue(json.loads(on.stdout)["on_edge"])
        off = subprocess.run(
            [str(bin_path), "point-on-edge", "--x", "5", "--y", "5"],
            input=ring, check=True, capture_output=True, text=True)
        self.assertFalse(json.loads(off.stdout)["on_edge"])

    def test_classify_boundary_inside_outside(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        body = json.dumps({"exterior": RING, "holes": []})
        for x, y, expect in [
            ("5", "0", "boundary"),
            ("5", "5", "inside"),
            ("20", "20", "outside"),
        ]:
            proc = subprocess.run(
                [str(bin_path), "point-in-polygon", "--x", x, "--y", y,
                 "--classify"],
                input=body, check=True, capture_output=True, text=True)
            out = json.loads(proc.stdout)
            self.assertEqual(out["class"], expect, msg=(x, y, out))


if __name__ == "__main__":
    unittest.main()
