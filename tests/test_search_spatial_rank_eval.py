#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.spatial_rank_eval import (  # noqa: E402
    evaluate_spatial_rank_case,
    evaluate_spatial_rank_suite,
)


class SpatialRankEvalTest(unittest.TestCase):
    def test_case_and_suite(self):
        case = evaluate_spatial_rank_case({
            "case_id": "c1",
            "expected_ids": ["a", "b"],
            "observed_ids": ["x", "a", "b"],
        })
        self.assertFalse(case["invented"])
        self.assertFalse(case["hit_at_1"])
        self.assertTrue(case["hit_at_5"])
        self.assertAlmostEqual(case["mrr"], 0.5)
        suite = evaluate_spatial_rank_suite([
            {
                "case_id": "c1",
                "expected_ids": ["a", "b"],
                "observed_ids": ["x", "a", "b"],
            },
            {
                "case_id": "c2",
                "expected_ids": ["z"],
                "observed_ids": ["z"],
            },
        ])
        self.assertEqual(suite["case_count"], 2)
        self.assertAlmostEqual(suite["mean_mrr"], 0.75)


if __name__ == "__main__":
    unittest.main()
