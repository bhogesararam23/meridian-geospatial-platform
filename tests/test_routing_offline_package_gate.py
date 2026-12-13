#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.offline_package_gate import (  # noqa: E402
    plan_offline_package_gate,
    score_offline_package_gate,
)


class OfflinePackageGateTest(unittest.TestCase):
    def test_refuses_soft_mode_production_claim(self):
        plan = plan_offline_package_gate(package_id="pkg-1")
        ev = {s["id"]: True for s in plan["steps"]}
        bad = score_offline_package_gate(
            plan, ev, soft_mode_production_ready=True)
        self.assertFalse(bad["complete"])
        self.assertTrue(bad["soft_mode_production_claim_refused"])
        self.assertFalse(bad["production_ready"])
        good = score_offline_package_gate(plan, ev)
        self.assertTrue(good["complete"])
        self.assertFalse(good["production_ready"])


if __name__ == "__main__":
    unittest.main()
