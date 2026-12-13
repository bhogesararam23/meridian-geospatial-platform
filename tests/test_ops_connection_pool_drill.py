#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.connection_pool_drill import (  # noqa: E402
    plan_connection_pool_drill,
)


class ConnectionPoolDrillTest(unittest.TestCase):
    def test_never_enables_budget(self):
        plan = plan_connection_pool_drill(max_server_conn=100)
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["pg_budget_enabled"])
        self.assertFalse(plan["drill_complete"])
        self.assertFalse(plan["executed"])


if __name__ == "__main__":
    unittest.main()
