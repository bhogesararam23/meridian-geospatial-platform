#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.rollback_plan import (  # noqa: E402
    plan_graceful_rollback,
    score_rollback_evidence,
)


class OpsRollbackPlanTest(unittest.TestCase):
    def test_plan_and_score(self):
        plan = plan_graceful_rollback(
            failed_release_id="rel-2",
            rollback_release_id="rel-1",
            reason="health_red",
        )
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["completed"])
        self.assertFalse(score_rollback_evidence(plan, {})["complete"])
        full = {s["id"]: True for s in plan["steps"]}
        self.assertTrue(score_rollback_evidence(plan, full)["complete"])


if __name__ == "__main__":
    unittest.main()
