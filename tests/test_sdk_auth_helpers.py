#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sdks" / "python"))

from meridian_client.auth import (  # noqa: E402
    apply_auth_headers,
    auth_mode_inventory,
    bearer_header,
)
from meridian_client.rate_limit import (  # noqa: E402
    inventory_client_budgets,
    plan_sdk_rate_limits,
)


class SdkAuthHelpersTest(unittest.TestCase):
    def test_bearer_and_inventory(self):
        h = bearer_header("test-key")
        self.assertEqual(h["Authorization"], "Bearer test-key")
        inv = auth_mode_inventory()
        self.assertFalse(inv["credentials_invented"])
        merged = apply_auth_headers({"X-Trace": "1"}, api_key="abc")
        self.assertEqual(merged["Authorization"], "Bearer abc")
        self.assertEqual(merged["X-Trace"], "1")

    def test_rate_limit_helpers(self):
        inv = inventory_client_budgets()
        self.assertEqual(inv["gateway_reserve_default"], 1)
        plan = plan_sdk_rate_limits(endpoints=["search"], multiply=2.0)
        self.assertEqual(plan["endpoint_count"], 1)
        self.assertEqual(plan["endpoints"][0]["suggested_rps"], 10.0)
        self.assertFalse(plan["executed"])


if __name__ == "__main__":
    unittest.main()
