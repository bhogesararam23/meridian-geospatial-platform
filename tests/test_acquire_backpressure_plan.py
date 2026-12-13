#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.backpressure_plan import (  # noqa: E402
    filter_tickets_for_backpressure,
    plan_backpressure,
)


class AcquireBackpressurePlanTest(unittest.TestCase):
    def test_admit_and_pause(self):
        ok = plan_backpressure(pending_count=10, inflight_count=2)
        self.assertEqual(ok["action"], "admit")
        self.assertFalse(ok["executed"])
        pause = plan_backpressure(
            pending_count=100, inflight_count=40,
            max_pending=50, max_inflight=32)
        self.assertEqual(pause["action"], "pause_admit")
        tickets = [{"job_id": "a", "priority": 10}, {"job_id": "b", "priority": 1}]
        shed = plan_backpressure(
            pending_count=40, inflight_count=10,
            max_pending=50, max_inflight=32, high_water_pending=30)
        self.assertEqual(shed["action"], "shed_low_priority")
        filtered = filter_tickets_for_backpressure(tickets, shed)
        self.assertEqual(filtered["admit_count"], 1)
        self.assertEqual(filtered["admit"][0]["job_id"], "b")


if __name__ == "__main__":
    unittest.main()
