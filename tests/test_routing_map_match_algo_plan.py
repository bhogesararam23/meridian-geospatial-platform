#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.map_match_algo_plan import (  # noqa: E402
    plan_algorithm_bakeoff,
    score_bakeoff,
)


class MapMatchAlgoPlanTest(unittest.TestCase):
    def test_plan_and_score(self):
        plan = plan_algorithm_bakeoff(
            cases=[{
                "case_id": "c1",
                "payloads": {
                    "greedy": {"matches": [{"ok": True}]},
                    "viterbi": {"matches": [{"ok": True}, {"ok": True}]},
                },
            }],
        )
        self.assertFalse(plan["executed"])
        self.assertEqual(plan["case_count"], 1)
        scored = score_bakeoff(
            payloads_by_case={
                "c1": {
                    "greedy": {
                        "match_fraction": 0.8,
                        "snap_p50_m": 12.0,
                    },
                    "viterbi": {
                        "match_fraction": 0.9,
                        "snap_p50_m": 8.0,
                    },
                },
            },
        )
        self.assertIsNone(scored["winner"])
        self.assertEqual(scored["case_count"], 1)
        delta = scored["cases"][0]["comparisons"][0]["delta_match_fraction"]
        self.assertAlmostEqual(delta, 0.1)


if __name__ == "__main__":
    unittest.main()
