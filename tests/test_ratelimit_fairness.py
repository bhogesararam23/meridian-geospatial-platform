#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.gateway.ratelimit import fairness_from_usage  # noqa: E402


class RateLimitFairnessTest(unittest.TestCase):
    def test_dominant_key_flagged(self):
        summary = {
            "by_key": [
                {"prefix": "aaaa", "requests": 90, "errors": 1},
                {"prefix": "bbbb", "requests": 10, "errors": 0},
            ],
        }
        f = fairness_from_usage(summary, dominant_share=0.8)
        self.assertTrue(f["has_dominant_key"])
        self.assertEqual(f["dominant_keys"][0]["prefix"], "aaaa")
        self.assertAlmostEqual(f["dominant_keys"][0]["share"], 0.9)
        self.assertGreater(f["hhi"], 0.8)

    def test_balanced_keys(self):
        summary = {
            "by_key": [
                {"prefix": "a", "requests": 50, "errors": 0},
                {"prefix": "b", "requests": 50, "errors": 0},
            ],
        }
        f = fairness_from_usage(summary)
        self.assertFalse(f["has_dominant_key"])
        self.assertAlmostEqual(f["hhi"], 0.5)


if __name__ == "__main__":
    unittest.main()
