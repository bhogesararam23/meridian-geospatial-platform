#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.observability_plan import (  # noqa: E402
    plan_observability,
    score_observability,
)


class OpsObservabilityPlanTest(unittest.TestCase):
    def test_plan_and_score(self):
        plan = plan_observability(services=["gateway", "search"])
        self.assertFalse(plan["complete"])
        self.assertEqual(plan["service_count"], 2)
        empty = score_observability(plan, {})
        self.assertFalse(empty["complete"])
        # Fill all required signals for gateway only
        ev = {
            "gateway": {s["id"]: True for s in plan["services"][0]["signals"]
                        if s.get("required")},
        }
        partial = score_observability(plan, ev)
        self.assertIn("search", partial["missing_services"])


if __name__ == "__main__":
    unittest.main()
