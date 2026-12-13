"""Rust coords-aabb CLI vs Python coords_aabb helper."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import coords_aabb  # noqa: E402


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
    def test_python_empty(self):
        self.assertIsNone(coords_aabb([]))

    def test_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        pts = [[1.0, 2.0], [-3.0, 4.0], [0.0, -1.0]]
        py = coords_aabb(pts)
        assert py is not None
        proc = subprocess.run(
            [str(bin_path), "coords-aabb"],
            input=json.dumps(pts), check=True, capture_output=True, text=True)
        out = json.loads(proc.stdout)
        self.assertEqual(out["min_lon"], py[0])
        self.assertEqual(out["min_lat"], py[1])
        self.assertEqual(out["max_lon"], py[2])
        self.assertEqual(out["max_lat"], py[3])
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
