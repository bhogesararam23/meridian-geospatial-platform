#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.cancel_recovery_compose import (  # noqa: E402
    plan_cancel_recovery,
)


class CancelRecoveryComposeTest(unittest.TestCase):
    def test_composes(self):
        plan = plan_cancel_recovery(
            tickets=[
                {
                    "job_id": "j1",
                    "status": "leased",
                    "lease_expires_at": 1.0,
                },
            ],
            cancel_job_ids=["j1"],
            now=100.0,
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["executed"])
        self.assertIsNone(plan["bus"])
        self.assertIsNotNone(plan["cancel"])
        self.assertIsNotNone(plan["lease_recovery"])


if __name__ == "__main__":
    unittest.main()
