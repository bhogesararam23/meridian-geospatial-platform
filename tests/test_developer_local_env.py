#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.developer.local_env import (  # noqa: E402
    plan_local_env,
    score_local_env,
)


class DeveloperLocalEnvTest(unittest.TestCase):
    def test_sdk_offline_profile(self):
        plan = plan_local_env(profile="sdk_offline")
        self.assertFalse(plan["complete"])
        empty = score_local_env(plan, {})
        self.assertFalse(empty["complete"])
        ev = {s["id"]: True for s in plan["steps"] if s["required"]}
        self.assertTrue(score_local_env(plan, ev)["complete"])


if __name__ == "__main__":
    unittest.main()
