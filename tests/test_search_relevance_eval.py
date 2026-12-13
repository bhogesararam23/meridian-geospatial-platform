#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search import relevance_eval as RE  # noqa: E402


class SearchRelevanceEvalTest(unittest.TestCase):
    def test_hit_and_mrr(self):
        ranked = ["a", "b", "c"]
        self.assertTrue(RE.hit_at_k(ranked, ["c"], k=3))
        self.assertFalse(RE.hit_at_k(ranked, ["c"], k=2))
        self.assertAlmostEqual(RE.reciprocal_rank(ranked, ["c"]), 1 / 3)

    def test_suite(self):
        cases = [
            {
                "query_id": "q1",
                "expected_ids": ["de-wilmington"],
                "results": [
                    {"entity_id": "de-dover"},
                    {"entity_id": "de-wilmington"},
                ],
            },
            {
                "query_id": "q2",
                "expected_ids": ["missing"],
                "hits": [{"id": "other"}],
            },
        ]
        rep = RE.evaluate_suite(cases, ks=(1, 2))
        self.assertEqual(rep["case_count"], 2)
        self.assertAlmostEqual(rep["mrr"], (0.5 + 0.0) / 2)
        self.assertEqual(rep["hit_rates"]["hit@1"], 0.0)
        self.assertEqual(rep["hit_rates"]["hit@2"], 0.5)


if __name__ == "__main__":
    unittest.main()
