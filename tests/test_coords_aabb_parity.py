"""Rust coords-aabb CLI vs Python min/max."""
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


class CoordsAabbParityTest(unittest.TestCase):
    def test_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        pts = [[1.0, 2.0], [-3.0, 4.0], [0.0, -1.0]]
        proc = subprocess.run(
            [str(bin_path), "coords-aabb"],
            input=json.dumps(pts), check=True, capture_output=True, text=True)
        out = json.loads(proc.stdout)
        self.assertEqual(out["min_lon"], -3.0)
        self.assertEqual(out["min_lat"], -1.0)
        self.assertEqual(out["max_lon"], 1.0)
        self.assertEqual(out["max_lat"], 4.0)
        self.assertEqual(out["count"], 3)

    def test_empty(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        proc = subprocess.run(
            [str(bin_path), "coords-aabb"],
            input="[]", check=True, capture_output=True, text=True)
        out = json.loads(proc.stdout)
        self.assertTrue(out.get("empty"))


if __name__ == "__main__":
    unittest.main()
