#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.disaster_recovery import plan_disaster_recovery  # noqa: E402
from meridian.ops.recovery_evidence import (  # noqa: E402
    evaluate_artifact_integrity_evidence,
    evaluate_disaster_recovery_evidence,
    evaluate_pitr_evidence,
    evaluate_supply_chain_evidence,
    evaluate_tls_evidence,
    ops_readiness,
)


class OpsRecoveryEvidenceTest(unittest.TestCase):
    def test_missing_evidence_incomplete(self):
        p = evaluate_pitr_evidence(None)
        self.assertFalse(p["complete"])
        t = evaluate_tls_evidence(None)
        self.assertFalse(t["complete"])
        r = ops_readiness()
        self.assertFalse(r["complete"])

    def test_passed_evidence_marks_complete(self):
        with tempfile.TemporaryDirectory() as td:
            pitr = Path(td) / "pitr.json"
            tls = Path(td) / "tls.json"
            supply = Path(td) / "supply.json"
            pitr.write_text(json.dumps({
                "drill_id": "d1",
                "started_at": "2026-12-13T00:00:00Z",
                "restored_at": "2026-12-13T00:05:00Z",
                "wal_target": "000000010000000000000001",
                "outcome": "passed",
            }), encoding="utf-8")
            tls.write_text(json.dumps({
                "endpoint": "https://localhost:8443/health",
                "probed_at": "2026-12-13T00:00:00Z",
                "protocol": "TLSv1.3",
                "outcome": "passed",
            }), encoding="utf-8")
            supply.write_text(json.dumps({
                "tool": "pip-audit",
                "probed_at": "2026-12-13T00:00:00Z",
                "target": "requirements.txt",
                "outcome": "passed",
            }), encoding="utf-8")
            r = ops_readiness(
                pitr_evidence=pitr, tls_evidence=tls,
                supply_chain_evidence=supply)
            self.assertTrue(r["complete"])
            self.assertTrue(r["pitr"]["complete"])
            self.assertTrue(r["tls"]["complete"])
            self.assertTrue(r["supply_chain"]["complete"])
            self.assertFalse(evaluate_supply_chain_evidence(None)["complete"])

    def test_config_outcome_failed_not_complete(self):
        with tempfile.TemporaryDirectory() as td:
            pitr = Path(td) / "pitr.json"
            pitr.write_text(json.dumps({
                "drill_id": "d1",
                "started_at": "x",
                "restored_at": "y",
                "wal_target": "z",
                "outcome": "failed",
            }), encoding="utf-8")
            self.assertFalse(evaluate_pitr_evidence(pitr)["complete"])

    def test_artifact_integrity_evidence(self):
        self.assertFalse(evaluate_artifact_integrity_evidence(None)["complete"])
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "cas.json"
            path.write_text(json.dumps({
                "probed_at": "2026-12-13T00:00:00Z",
                "store_root": "/tmp/archive",
                "sample_limit": 32,
                "sample_ok": True,
                "outcome": "passed",
            }), encoding="utf-8")
            self.assertTrue(evaluate_artifact_integrity_evidence(path)["complete"])
            bad = Path(td) / "bad.json"
            bad.write_text(json.dumps({
                "probed_at": "x",
                "store_root": "/tmp",
                "sample_limit": 8,
                "sample_ok": False,
                "outcome": "passed",
            }), encoding="utf-8")
            self.assertFalse(evaluate_artifact_integrity_evidence(bad)["complete"])
            r = ops_readiness(
                artifact_integrity_evidence=path,
                require_artifact_integrity=True,
            )
            self.assertFalse(r["complete"])  # PITR/TLS/supply still missing
            self.assertTrue(r["artifact_integrity"]["complete"])

    def test_disaster_recovery_evidence_optional_gate(self):
        bare = evaluate_disaster_recovery_evidence(None, None)
        self.assertFalse(bare["complete"])
        self.assertFalse(bare["dr_complete"])
        plan = plan_disaster_recovery(
            incident_id="inc-t",
            primary_archive="data/archive",
            standby_release_id="rel-b",
            failed_release_id="rel-a",
        )
        empty = evaluate_disaster_recovery_evidence(plan, {})
        self.assertFalse(empty["evidence_complete"])
        r = ops_readiness(
            disaster_recovery_plan=plan,
            disaster_recovery_evidence={},
            require_disaster_recovery=True,
        )
        self.assertFalse(r["complete"])
        self.assertIn("disaster_recovery", r)
        self.assertFalse(r["disaster_recovery"]["dr_complete"])


if __name__ == "__main__":
    unittest.main()
