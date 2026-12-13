#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search import reverse_eval as RE  # noqa: E402


class ReverseEvalTest(unittest.TestCase):
    def test_suite(self):
        cases = [{
            "query_id": "p1",
            "lon": -75.5,
            "lat": 39.7,
            "expected_ids": ["de-wilmington"],
            "results": [
                {"entity_id": "de-dover"},
                {"entity_id": "de-wilmington"},
            ],
        }]
        rep = RE.evaluate_reverse_suite(cases, ks=(1, 2))
        self.assertEqual(rep["case_count"], 1)
        self.assertAlmostEqual(rep["mrr"], 0.5)
        self.assertEqual(rep["hit_rates"]["hit@2"], 1.0)


if __name__ == "__main__":
    unittest.main()
