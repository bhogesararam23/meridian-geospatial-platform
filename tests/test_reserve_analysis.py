"""Rate-limit reserve analytical helpers."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.gateway.reserve_analysis import (  # noqa: E402
    compare_reserves, expected_db_claims, write_amplification,
)


class ReserveAnalysisTest(unittest.TestCase):
    def test_reserve_1(self):
        self.assertEqual(expected_db_claims(100, 1), 100)
        self.assertAlmostEqual(write_amplification(100, 1), 1.0)

    def test_reserve_8(self):
        self.assertEqual(expected_db_claims(100, 8), 13)
        self.assertLess(write_amplification(100, 8), 0.2)

    def test_compare(self):
        doc = compare_reserves(200, [1, 4, 8])
        self.assertEqual(doc["allowed"], 200)
        self.assertEqual(len(doc["rows"]), 3)
        self.assertGreater(
            doc["rows"][0]["db_claims"], doc["rows"][-1]["db_claims"])


if __name__ == "__main__":
    unittest.main()
