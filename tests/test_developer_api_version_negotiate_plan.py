#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.developer.api_version_negotiate_plan import (  # noqa: E402
    plan_api_version_negotiate,
)


class ApiVersionNegotiatePlanTest(unittest.TestCase):
    def test_fallback(self):
        plan = plan_api_version_negotiate(
            requested="v2",
            supported=["v1"],
        )
        self.assertEqual(plan["chosen"], "v1")
        self.assertFalse(plan["exact_match"])
        self.assertFalse(plan["endpoints_invented"])


if __name__ == "__main__":
    unittest.main()
