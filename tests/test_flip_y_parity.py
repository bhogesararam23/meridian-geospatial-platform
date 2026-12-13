#!/usr/bin/env python3
"""Python vs Rust flip-y MVT coordinate transform."""
from __future__ import annotations

import json
import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXTENT = 4096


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


@unittest.skipUnless(_geo_bin(), "meridian-geo release binary not built")
class FlipYParityTest(unittest.TestCase):
    def test_extent_4096(self):
        ring = [[10.0, 20.0], [50.0, 60.0]]
        expect = [[x, EXTENT - y] for x, y in ring]
        raw = subprocess.check_output(
            [_geo_bin(), "flip-y", "--extent", str(EXTENT)],
            input=json.dumps(ring).encode(),
        )
        got = json.loads(raw)["ring"]
        self.assertEqual(got, expect)


if __name__ == "__main__":
    unittest.main()
