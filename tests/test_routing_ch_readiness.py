#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.ch_readiness import (  # noqa: E402
    plan_ch_readiness,
    score_ch_readiness,
)


class RoutingChReadinessTest(unittest.TestCase):
    def test_never_production_wired(self):
        plan = plan_ch_readiness(graph_id="de-fixture")
        self.assertFalse(plan["production_wired"])
        ev = {s["id"]: True for s in plan["steps"]}
        scored = score_ch_readiness(
            plan, ev, measured_speedup=2.0, min_speedup=1.5)
        self.assertTrue(scored["research_complete"])
        self.assertFalse(scored["production_wired"])


if __name__ == "__main__":
    unittest.main()
