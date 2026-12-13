#!/usr/bin/env python3
from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire import job_protocol as JP  # noqa: E402
from meridian.acquire.lease_recovery import (  # noqa: E402
    apply_requeue_pending,
    plan_lease_recovery,
)


class AcquireLeaseRecoveryTest(unittest.TestCase):
    def test_expired_reclaim(self):
        t = JP.new_ticket(kind="extract", job_id="j1")
        t = JP.mark_leased(t, "w1", ttl_s=1.0)
        t["lease_expires_at"] = time.time() - 10
        plan = plan_lease_recovery([t], now=time.time())
        self.assertEqual(plan["reclaim_count"], 1)
        self.assertEqual(plan["reclaim"][0]["action"], "requeue_pending")
        self.assertFalse(plan["executed"])
        applied = apply_requeue_pending([t], plan)
        self.assertEqual(applied["changed_count"], 1)
        self.assertEqual(applied["tickets"][0]["status"], "pending")


if __name__ == "__main__":
    unittest.main()
