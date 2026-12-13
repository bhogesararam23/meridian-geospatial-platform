#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.storage_recovery import (  # noqa: E402
    plan_storage_recovery,
    score_storage_recovery,
)


class StorageRecoveryTest(unittest.TestCase):
    def test_never_auto_recovered(self):
        plan = plan_storage_recovery(
            archive_root="data/archive", reason="disk replace")
        self.assertFalse(plan["recovered"])
        full = {c["id"]: True for c in plan["checks"]}
        scored = score_storage_recovery(plan, full)
        self.assertTrue(scored["evidence_complete"])
        self.assertFalse(scored["recovered"])


if __name__ == "__main__":
    unittest.main()
