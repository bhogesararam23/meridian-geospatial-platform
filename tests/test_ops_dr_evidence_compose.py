#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.dr_evidence_compose import compose_dr_evidence  # noqa: E402


class DrEvidenceComposeTest(unittest.TestCase):
    def test_incomplete_without_evidence(self):
        out = compose_dr_evidence(
            incident_id="inc-1",
            primary_archive="/tmp/archive",
            standby_release_id="r-standby",
            failed_release_id="r-failed",
            cluster_id="pg-1",
            tls_endpoint="https://example.test",
        )
        self.assertFalse(out["pitr_complete"])
        self.assertFalse(out["tls_complete"])
        self.assertFalse(out["drill_complete"])
        self.assertFalse(out["executed"])


if __name__ == "__main__":
    unittest.main()
