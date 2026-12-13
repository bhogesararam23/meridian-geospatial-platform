#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.tls_plan import (  # noqa: E402
    plan_tls_deployment,
    score_tls_deployment,
)


class OpsTlsPlanTest(unittest.TestCase):
    def test_plan_and_score(self):
        plan = plan_tls_deployment(endpoint="https://localhost:8443/health")
        self.assertFalse(plan["complete"])
        self.assertFalse(score_tls_deployment(plan, {})["complete"])
        ev = {s["id"]: True for s in plan["steps"]}
        self.assertTrue(score_tls_deployment(plan, ev)["complete"])


if __name__ == "__main__":
    unittest.main()
