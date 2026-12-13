#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.developer.auth_plan import (  # noqa: E402
    inventory_auth_modes,
    plan_client_auth,
    score_auth_evidence,
)


class DeveloperAuthPlanTest(unittest.TestCase):
    def test_inventory_and_plan(self):
        inv = inventory_auth_modes()
        self.assertFalse(inv["hosted_idp"])
        self.assertGreaterEqual(inv["mode_count"], 2)
        plan = plan_client_auth(mode_id="api_key_header", scopes=["search"])
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["credentials_invented"])
        self.assertFalse(score_auth_evidence(plan, {})["complete"])
        full = {k: True for k in plan["required_evidence"]}
        self.assertTrue(score_auth_evidence(plan, full)["complete"])


if __name__ == "__main__":
    unittest.main()
