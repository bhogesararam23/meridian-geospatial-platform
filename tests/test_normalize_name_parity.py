#!/usr/bin/env python3
"""Python vs Rust place-name normalization parity."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.match.engine import normalize_name  # noqa: E402


def _geo_bin() -> str | None:
    p = os.environ.get("MERIDIAN_GEO_BIN")
    if p:
        return p
    for cand in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
    ):
        if cand.is_file():
            return str(cand)
    return None


CASES = [
    "  Wilmington, DE! ",
    "New   Castle",
    "...",
    "Route-13 / US 13",
    "O'Neill",
    "",
]


@unittest.skipUnless(_geo_bin(), "meridian-geo release binary not built")
class NormalizeNameParityTest(unittest.TestCase):
    def test_cases(self):
        bin_path = _geo_bin()
        assert bin_path
        for raw in CASES:
            py = normalize_name(raw)
            out = subprocess.check_output(
                [bin_path, "normalize-name", "--text", raw], text=True)
            rust = json.loads(out)["normalized"]
            self.assertEqual(py, rust, msg=repr(raw))


if __name__ == "__main__":
    unittest.main()
