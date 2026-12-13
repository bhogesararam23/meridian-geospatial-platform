#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.browser_decode_plan import (  # noqa: E402
    plan_browser_decode_verify,
    summarize_browser_decode,
)


class TileBrowserDecodePlanTest(unittest.TestCase):
    def test_compose(self):
        plan = plan_browser_decode_verify(
            release_id="r1",
            tileset_id="demo",
            sample_xyz=["6/33/21.mvt"],
        )
        self.assertFalse(plan["activatable"])
        self.assertFalse(plan["rewrite_webgl2"])
        self.assertEqual(
            plan["decode_offload"]["recommendation"], "retain_main_thread")
        roll = summarize_browser_decode(plan)
        self.assertEqual(roll["recommendation"], "retain_main_thread")


if __name__ == "__main__":
    unittest.main()
