#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.retry_budget_compose import (  # noqa: E402
    plan_retry_budget_compose,
)


class RetryBudgetComposeTest(unittest.TestCase):
    def test_composes_without_infinite_retries(self):
        plan = plan_retry_budget_compose(
            tickets=[
                {
                    "job_id": "j1",
                    "status": "retry_wait",
                    "attempt": 2,
                    "max_attempts": 3,
                    "retry_budget_s": 60,
                },
                {
                    "job_id": "j2",
                    "status": "dead_letter",
                    "attempt": 3,
                    "max_attempts": 3,
                    "last_error": "boom",
                },
            ],
            elapsed_s=10.0,
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["infinite_retries"])
        self.assertIsNone(plan["bus"])
        self.assertEqual(plan["retry_budget_count"], 2)


if __name__ == "__main__":
    unittest.main()
