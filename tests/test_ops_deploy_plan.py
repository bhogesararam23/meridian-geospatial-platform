#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.deploy_plan import (  # noqa: E402
    plan_graceful_deploy,
    score_deploy_evidence,
)


class DeployPlanTest(unittest.TestCase):
    def test_plan_and_score(self):
        plan = plan_graceful_deploy(
            release_id="rel-2", rollback_release_id="rel-1")
        self.assertFalse(plan["completed"])
        self.assertGreaterEqual(len(plan["steps"]), 7)
        empty = score_deploy_evidence(plan, {})
        self.assertFalse(empty["ok"])
        full = {s["id"]: True for s in plan["steps"]}
        scored = score_deploy_evidence(plan, full)
        self.assertTrue(scored["complete"])


if __name__ == "__main__":
    unittest.main()
