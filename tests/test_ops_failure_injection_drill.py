#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.failure_injection_drill import (  # noqa: E402
    plan_failure_injection_drill,
)


class FailureInjectionDrillTest(unittest.TestCase):
    def test_incomplete_without_live_evidence(self):
        plan = plan_failure_injection_drill(
            drill_id="fi-1",
            modes=["worker_crash_mid_lease"],
            inject_job_ids=["j1"],
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["drill_complete"])
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["outages_invented"])
        self.assertEqual(plan["inject"]["fail_job_ids"], ["j1"])


if __name__ == "__main__":
    unittest.main()
