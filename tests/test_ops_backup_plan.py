#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.backup_plan import (  # noqa: E402
    plan_backup_pitr,
    score_backup_pitr,
)


class OpsBackupPlanTest(unittest.TestCase):
    def test_plan_and_score(self):
        plan = plan_backup_pitr(cluster_id="pilot")
        self.assertFalse(plan["complete"])
        self.assertFalse(score_backup_pitr(plan, {})["complete"])
        ev = {s["id"]: True for s in plan["steps"]}
        self.assertTrue(score_backup_pitr(plan, ev)["complete"])


if __name__ == "__main__":
    unittest.main()
