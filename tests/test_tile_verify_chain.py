#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.verify_chain import (  # noqa: E402
    plan_verify_chain,
    score_verify_chain,
)


class TileVerifyChainTest(unittest.TestCase):
    def test_plan_and_score(self):
        plan = plan_verify_chain(
            release_id="rel-1",
            tileset_id="demo",
            sample_digests=["sha256:abc"],
            sample_xyz=["6/33/21.mvt"],
        )
        self.assertFalse(plan["activatable"])
        self.assertFalse(plan["complete"])
        empty = score_verify_chain(plan, {})
        self.assertFalse(empty["complete"])
        ev = {s["id"]: True for s in plan["steps"] if s["required"]}
        full = score_verify_chain(plan, ev)
        self.assertTrue(full["complete"])
        self.assertFalse(full["activatable"])


if __name__ == "__main__":
    unittest.main()
