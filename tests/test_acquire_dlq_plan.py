#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire import job_protocol as JP  # noqa: E402
from meridian.acquire.dlq_plan import (  # noqa: E402
    inventory_dead_letters,
    plan_dlq_actions,
    plan_retry_budget_gate,
)


class AcquireDlqPlanTest(unittest.TestCase):
    def test_inventory_and_quarantine(self):
        t = JP.new_ticket(kind="extract", max_attempts=2, retry_budget_s=60.0)
        t["status"] = "dead_letter"
        t["attempt"] = 2
        t["last_error"] = "boom"
        inv = inventory_dead_letters([t, {"status": "pending"}])
        self.assertEqual(inv["dead_letter_count"], 1)
        plan = plan_dlq_actions([t], allow_replay=True, require_owner_ack=True)
        self.assertFalse(plan["executed"])
        self.assertEqual(plan["quarantine_count"], 1)
        self.assertEqual(plan["replay_count"], 0)

    def test_retry_budget_gate(self):
        t = JP.new_ticket(kind="hash", max_attempts=3, retry_budget_s=100.0)
        t["attempt"] = 1
        ok = plan_retry_budget_gate(t, elapsed_s=10.0)
        self.assertTrue(ok["allowed"])
        exhausted = plan_retry_budget_gate(t, elapsed_s=100.0)
        self.assertFalse(exhausted["allowed"])
        self.assertEqual(exhausted["suggest_status"], "dead_letter")


if __name__ == "__main__":
    unittest.main()
