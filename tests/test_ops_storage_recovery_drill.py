#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.storage_recovery_drill import (  # noqa: E402
    plan_storage_recovery_drill,
)


class StorageRecoveryDrillTest(unittest.TestCase):
    def test_incomplete_without_live_evidence(self):
        plan = plan_storage_recovery_drill(
            archive_root="/tmp/cas",
            reason="disk failure drill",
            evidence={"catalogue_inventory_available": True},
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["drill_complete"])
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["pitr_claimed"])
        self.assertFalse(plan["evidence_score"]["recovered"])


if __name__ == "__main__":
    unittest.main()
