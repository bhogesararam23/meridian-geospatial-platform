#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire import job_protocol as JP  # noqa: E402
from meridian.acquire.backpressure_plan import (  # noqa: E402
    filter_tickets_for_backpressure,
    plan_backpressure,
)
from meridian.acquire.cancel_plan import (  # noqa: E402
    apply_cancel_flags,
    plan_cancel_jobs,
)
from meridian.acquire.dlq_plan import plan_retry_budget_gate  # noqa: E402


class AcquireBackpressureCancelIntegrationTest(unittest.TestCase):
    def test_shed_then_cancel_low_priority(self):
        tickets = [
            JP.new_ticket(kind="extract", job_id="hi", priority=1),
            JP.new_ticket(kind="extract", job_id="lo", priority=200),
            JP.new_ticket(kind="hash", job_id="mid", priority=50),
        ]
        bp = plan_backpressure(
            pending_count=40, inflight_count=10,
            max_pending=50, max_inflight=32,
            high_water_pending=30,
        )
        self.assertEqual(bp["action"], "shed_low_priority")
        filtered = filter_tickets_for_backpressure(tickets, bp)
        admit_ids = {t["job_id"] for t in filtered["admit"]}
        self.assertIn("hi", admit_ids)
        defer_ids = [t["job_id"] for t in filtered["defer"]]
        cancel = plan_cancel_jobs(
            filtered["defer"], job_ids=defer_ids)
        applied = apply_cancel_flags(filtered["defer"], cancel)
        self.assertGreaterEqual(applied["changed_count"], 1)
        for t in applied["tickets"]:
            if t.get("cancel_requested"):
                gate = plan_retry_budget_gate(t, elapsed_s=0.0)
                self.assertFalse(gate["allowed"])


if __name__ == "__main__":
    unittest.main()
