#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.disaster_recovery import (  # noqa: E402
    plan_disaster_recovery,
    score_disaster_recovery,
)


class DisasterRecoveryTest(unittest.TestCase):
    def test_compose_and_score(self):
        plan = plan_disaster_recovery(
            incident_id="inc-1",
            primary_archive="data/archive",
            standby_release_id="rel-standby",
            failed_release_id="rel-failed",
            migration_id="m1",
            cluster_id="pilot",
            tls_endpoint="https://localhost:8443/health",
        )
        self.assertFalse(plan["dr_complete"])
        self.assertIsNotNone(plan["migration"])
        self.assertIsNotNone(plan["migration_rollback"])
        self.assertIsNotNone(plan["backup"])
        self.assertIsNotNone(plan["tls"])
        self.assertIsNotNone(plan["rollback"])
        empty = score_disaster_recovery(plan, {})
        self.assertFalse(empty["evidence_complete"])
        self.assertIn("deploy", empty["missing_sections"])
        self.assertIn("rollback", empty["missing_sections"])
        self.assertIn("migration_rollback", empty["missing_sections"])
        self.assertIn("backup", empty["missing_sections"])
        self.assertIn("tls", empty["missing_sections"])


if __name__ == "__main__":
    unittest.main()
