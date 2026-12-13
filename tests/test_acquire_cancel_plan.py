#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire import job_protocol as JP  # noqa: E402
from meridian.acquire.cancel_plan import (  # noqa: E402
    apply_cancel_flags,
    plan_cancel_jobs,
)


class AcquireCancelPlanTest(unittest.TestCase):
    def test_plan_and_apply(self):
        a = JP.new_ticket(kind="extract", job_id="j1")
        b = JP.new_ticket(kind="hash", job_id="j2")
        b["status"] = "succeeded"
        plan = plan_cancel_jobs([a, b], job_ids=["j1", "j2"])
        self.assertEqual(plan["cancel_count"], 1)
        self.assertEqual(plan["cancel"][0]["job_id"], "j1")
        self.assertFalse(plan["executed"])
        applied = apply_cancel_flags([a, b], plan)
        self.assertEqual(applied["changed_count"], 1)
        self.assertTrue(applied["tickets"][0]["cancel_requested"])


if __name__ == "__main__":
    unittest.main()
