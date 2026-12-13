#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.alternatives_qc import (  # noqa: E402
    compare_alternative_sets,
    summarize_alternatives,
)


class AlternativesQcTest(unittest.TestCase):
    def test_summarize_diversity(self):
        result = {
            "best": {"segments": []},
            "best_cost": 100.0,
            "searches": 4,
            "alternatives": [
                {"stretch": 1.1, "shared_fraction": 0.4},
                {"stretch": 1.3, "shared_fraction": 0.6},
            ],
        }
        s = summarize_alternatives(result)
        self.assertTrue(s["ok"])
        self.assertEqual(s["alternative_count"], 2)
        self.assertAlmostEqual(s["stretch_min"], 1.1)
        self.assertAlmostEqual(s["diversity_score"], 0.5)

    def test_compare_sets(self):
        a = {"best": {}, "alternatives": [{"stretch": 1.2, "shared_fraction": 0.5}]}
        b = {"best": {}, "alternatives": [
            {"stretch": 1.1, "shared_fraction": 0.2},
            {"stretch": 1.4, "shared_fraction": 0.3},
        ]}
        d = compare_alternative_sets(a, b)
        self.assertEqual(d["count_delta"], 1)
        self.assertGreater(d["diversity_delta"], 0)


if __name__ == "__main__":
    unittest.main()
