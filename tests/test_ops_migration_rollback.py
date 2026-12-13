#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.migration_rollback import (  # noqa: E402
    plan_migration_rollback,
    score_migration_rollback,
)


class OpsMigrationRollbackTest(unittest.TestCase):
    def test_plan_and_score(self):
        plan = plan_migration_rollback(
            migration_id="m42", target_revision="rev-41")
        self.assertFalse(plan["executed"])
        self.assertFalse(score_migration_rollback(plan, {})["complete"])
        full = {s["id"]: True for s in plan["steps"]}
        self.assertTrue(score_migration_rollback(plan, full)["complete"])


if __name__ == "__main__":
    unittest.main()
