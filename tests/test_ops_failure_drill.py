#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.failure_drill import (  # noqa: E402
    plan_failure_drill,
    score_failure_drill,
)


class OpsFailureDrillTest(unittest.TestCase):
    def test_plan_and_score(self):
        plan = plan_failure_drill(
            drill_id="d1",
            modes=["cancel_requested", "cas_missing_digest"],
        )
        self.assertFalse(plan["complete"])
        self.assertEqual(len(plan["steps"]), 4)
        empty = score_failure_drill(plan, {})
        self.assertFalse(empty["complete"])
        ev = {s["id"]: True for s in plan["steps"]}
        self.assertTrue(score_failure_drill(plan, ev)["complete"])


if __name__ == "__main__":
    unittest.main()
