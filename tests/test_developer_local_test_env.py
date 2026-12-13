#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.developer.local_test_env import plan_local_test_env  # noqa: E402


class LocalTestEnvTest(unittest.TestCase):
    def test_no_sandbox(self):
        plan = plan_local_test_env(
            fixtures=[{"fixture_id": "health", "path": "/health"}],
            profile="sdk_offline",
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["sandbox_hosted"])
        self.assertFalse(plan["results_invented"])
        self.assertFalse(plan["executed"])


if __name__ == "__main__":
    unittest.main()
