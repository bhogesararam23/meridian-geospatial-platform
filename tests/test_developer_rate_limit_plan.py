#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.developer.rate_limit_plan import (  # noqa: E402
    inventory_client_budgets,
    plan_sdk_rate_limits,
    score_rate_limit_evidence,
)


class DeveloperRateLimitPlanTest(unittest.TestCase):
    def test_plan(self):
        inv = inventory_client_budgets()
        self.assertEqual(inv["gateway_reserve_default"], 1)
        self.assertFalse(inv["production_reserve_mutable"])
        plan = plan_sdk_rate_limits(endpoints=["search"], multiply=2.0)
        self.assertEqual(plan["endpoint_count"], 1)
        self.assertEqual(plan["endpoints"][0]["suggested_rps"], 10.0)
        self.assertFalse(plan["executed"])
        self.assertFalse(score_rate_limit_evidence(plan, {})["complete"])


if __name__ == "__main__":
    unittest.main()
