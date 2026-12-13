#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.pitr_drill import plan_pitr_drill  # noqa: E402


class PitrDrillTest(unittest.TestCase):
    def test_incomplete_without_evidence(self):
        plan = plan_pitr_drill(cluster_id="pilot-pg")
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["drill_complete"])
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["pitr_claimed"])
        self.assertTrue(plan["config_alone_insufficient"])


if __name__ == "__main__":
    unittest.main()
