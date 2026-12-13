#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.developer.rate_limit_smoke import plan_rate_limit_smoke  # noqa: E402


class RateLimitSmokeTest(unittest.TestCase):
    def test_reserve_stays_one(self):
        plan = plan_rate_limit_smoke()
        self.assertTrue(plan["ok"])
        self.assertEqual(plan["reserve_default"], 1)
        self.assertFalse(plan["reserve_raised"])
        self.assertFalse(plan["executed"])
        self.assertGreaterEqual(plan["row_count"], 1)


if __name__ == "__main__":
    unittest.main()
