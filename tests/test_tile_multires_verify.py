#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.multires_verify import plan_multires_verify  # noqa: E402


class MultiresVerifyTest(unittest.TestCase):
    def test_plan(self):
        out = plan_multires_verify(
            release_id="rel-1",
            tileset_id="ts-eval",
            min_zoom=0,
            max_zoom=2,
            west=-1.0,
            south=-1.0,
            east=1.0,
            north=1.0,
            sample_digests=["sha256:abc"],
        )
        self.assertFalse(out["activated"])
        self.assertFalse(out["executed"])
        self.assertIn("pyramid", out)
        self.assertIn("verify_chain", out)


if __name__ == "__main__":
    unittest.main()
