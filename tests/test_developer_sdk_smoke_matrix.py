#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.developer.sdk_smoke_matrix import plan_sdk_smoke_matrix  # noqa: E402


class SdkSmokeMatrixTest(unittest.TestCase):
    def test_matrix_rows(self):
        plan = plan_sdk_smoke_matrix(
            fixtures=[
                {"fixture_id": "health", "path": "/health", "method": "GET"},
            ],
            sdks=["python", "typescript"],
        )
        self.assertEqual(plan["row_count"], 2)
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["results_invented"])
        self.assertFalse(plan["reserve_raised"])


if __name__ == "__main__":
    unittest.main()
