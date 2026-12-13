#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.native_batch_plan import (  # noqa: E402
    plan_engine_batch,
    score_batch_evidence,
)


class NativeBatchPlanTest(unittest.TestCase):
    def test_accept_production_reject_research(self):
        plan = plan_engine_batch(["ring_area", "ch_query", "nope"])
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["simd_adopted"])
        ops = {r["op"] for r in plan["accepted"]}
        self.assertIn("ring_area", ops)
        self.assertNotIn("ch_query", ops)
        reasons = {r["reason"] for r in plan["rejected"]}
        self.assertIn("research_op_requires_allow_research", reasons)
        self.assertIn("unknown_op", reasons)
        allowed = plan_engine_batch(["ch_query"], allow_research=True)
        self.assertTrue(allowed["accepted"][0]["research_only"])
        self.assertFalse(score_batch_evidence(plan, {})["complete"])


if __name__ == "__main__":
    unittest.main()
