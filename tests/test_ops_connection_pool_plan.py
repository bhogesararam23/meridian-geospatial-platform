#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.connection_pool_plan import (  # noqa: E402
    plan_connection_pool,
    score_pool_evidence,
)


class OpsConnectionPoolPlanTest(unittest.TestCase):
    def test_sizing(self):
        plan = plan_connection_pool(
            max_server_conn=100,
            app_processes=2,
            workers_per_process=4,
            reserve_for_admin=4,
        )
        self.assertFalse(plan["enabled"])
        self.assertTrue(plan["pg_budget_default_off"])
        self.assertEqual(plan["usable_conn"], 96)
        self.assertEqual(plan["recommended_pool_per_process"], 48)
        self.assertFalse(score_pool_evidence(plan, {})["complete"])


if __name__ == "__main__":
    unittest.main()
