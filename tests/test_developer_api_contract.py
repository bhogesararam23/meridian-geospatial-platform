#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.developer.api_contract import (  # noqa: E402
    inventory_api_contracts,
    plan_contract_smoke,
)


class DeveloperApiContractTest(unittest.TestCase):
    def test_inventory_and_smoke(self):
        inv = inventory_api_contracts(sdk="python")
        self.assertFalse(inv["hosted_sandbox"])
        self.assertEqual(inv["api_major"], 1)
        self.assertGreaterEqual(inv["contract_count"], 3)
        smoke = plan_contract_smoke(["gateway_health"])
        self.assertFalse(smoke["executed"])
        self.assertEqual(smoke["step_count"], 1)


if __name__ == "__main__":
    unittest.main()
