#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.cdn_invalidate_plan import (  # noqa: E402
    plan_cdn_invalidation,
    summarize_invalidation,
)


class TileCdnInvalidatePlanTest(unittest.TestCase):
    def test_keys(self):
        plan = plan_cdn_invalidation(
            tileset_id="demo",
            digests=["sha256:abcd", "ef01"],
            xyz_paths=["6/33/21.mvt", "/6/33/22.mvt"],
            release_id="r1",
        )
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["activatable"])
        self.assertGreaterEqual(plan["key_count"], 4)
        self.assertTrue(any("by-digest/abcd" in k for k in plan["keys"]))
        roll = summarize_invalidation(plan)
        self.assertEqual(roll["key_count"], plan["key_count"])


if __name__ == "__main__":
    unittest.main()
