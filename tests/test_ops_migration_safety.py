#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.migration_safety import (  # noqa: E402
    plan_migration_safety,
    score_migration_evidence,
)


class MigrationSafetyTest(unittest.TestCase):
    def test_never_auto_safe(self):
        plan = plan_migration_safety(migration_id="20261213_foo")
        self.assertFalse(plan["safe_to_apply"])
        full = {c["id"]: True for c in plan["checks"]}
        scored = score_migration_evidence(plan, full)
        self.assertTrue(scored["evidence_complete"])
        self.assertFalse(scored["safe_to_apply"])


if __name__ == "__main__":
    unittest.main()
