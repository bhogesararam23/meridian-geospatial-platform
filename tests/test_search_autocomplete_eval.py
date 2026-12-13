#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search import autocomplete_eval as AE  # noqa: E402


class AutocompleteEvalTest(unittest.TestCase):
    def test_suite(self):
        cases = [
            {
                "query": "wil",
                "expected_ids": ["de-wilmington"],
                "suggestions": [
                    {"entity_id": "de-dover"},
                    {"entity_id": "de-wilmington"},
                ],
            },
            {
                "query": "zzz",
                "expected_ids": ["none"],
                "suggestions": [{"id": "other"}],
            },
        ]
        rep = AE.evaluate_autocomplete_suite(cases, ks=(1, 2))
        self.assertEqual(rep["case_count"], 2)
        self.assertAlmostEqual(rep["mrr"], 0.25)
        self.assertEqual(rep["hit_rates"]["hit@2"], 0.5)


if __name__ == "__main__":
    unittest.main()
