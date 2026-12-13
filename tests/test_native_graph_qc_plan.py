#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.native_graph_qc_plan import plan_graph_qc_batch  # noqa: E402


class NativeGraphQcPlanTest(unittest.TestCase):
    def test_plans_scc(self):
        plan = plan_graph_qc_batch(
            jobs=[
                {"graph_id": "g1", "op": "scc"},
                {"graph_id": "g1", "op": "ch_query"},
            ],
        )
        self.assertEqual(plan["job_count"], 1)
        self.assertEqual(plan["skipped_count"], 1)
        self.assertIsNone(plan["jobs"][0]["result"])
        self.assertFalse(plan["results_invented"])
        self.assertFalse(plan["production_wired"])


if __name__ == "__main__":
    unittest.main()
