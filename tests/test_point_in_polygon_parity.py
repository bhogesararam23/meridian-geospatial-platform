"""Python even-odd polygon+holes vs Rust point-in-polygon CLI."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.test_point_in_ring_parity import _point_in_ring_py  # noqa: E402


def _point_in_polygon_py(x, y, exterior, holes):
    if not _point_in_ring_py(x, y, exterior):
        return False
    for h in holes:
        if _point_in_ring_py(x, y, h):
            return False
    return True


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


EXTERIOR = [[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0], [0.0, 0.0]]
HOLE = [[4.0, 4.0], [6.0, 4.0], [6.0, 6.0], [4.0, 6.0], [4.0, 4.0]]
CASES = [
    (1.0, 1.0, True),
    (5.0, 5.0, False),
    (20.0, 20.0, False),
]


class PointInPolygonParityTest(unittest.TestCase):
    def test_rust_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        payload = json.dumps({"exterior": EXTERIOR, "holes": [HOLE]})
        for x, y, expect in CASES:
            with self.subTest(x=x, y=y):
                py = _point_in_polygon_py(x, y, EXTERIOR, [HOLE])
                self.assertEqual(py, expect)
                proc = subprocess.run(
                    [str(bin_path), "point-in-polygon", "--x", str(x), "--y", str(y)],
                    input=payload, check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)["inside"]
                self.assertEqual(py, rust)


if __name__ == "__main__":
    unittest.main()
