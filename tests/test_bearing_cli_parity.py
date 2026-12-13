"""Python routing._bearing vs Rust meridian-geo bearing CLI."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.engine import _bearing  # noqa: E402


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


CASES = [
    ((-75.55, 39.75), (-75.52, 39.16)),
    ((8.54, 47.37), (8.55, 47.38)),
    ((0.0, 0.0), (1.0, 0.0)),
    ((0.0, 0.0), (0.0, 1.0)),
]


class BearingCliParityTest(unittest.TestCase):
    def test_rust_cli_matches_python(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        for a, b in CASES:
            with self.subTest(a=a, b=b):
                py = _bearing(a, b)
                proc = subprocess.run(
                    [str(bin_path), "bearing",
                     "--lon1", str(a[0]), "--lat1", str(a[1]),
                     "--lon2", str(b[0]), "--lat2", str(b[1])],
                    check=True, capture_output=True, text=True)
                rust = json.loads(proc.stdout)["bearing_deg"]
                self.assertAlmostEqual(py, rust, places=9)


if __name__ == "__main__":
    unittest.main()
