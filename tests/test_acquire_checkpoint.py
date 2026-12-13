#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.checkpoint import (  # noqa: E402
    plan_checkpoint_recovery,
    plan_from_ticket_dir,
)
from meridian.acquire.job_protocol import new_ticket  # noqa: E402


class AcquireCheckpointTest(unittest.TestCase):
    def test_classify_resume_and_skip(self):
        a = new_ticket(kind="fetch", job_id="j1", idempotency_key="k1")
        b = new_ticket(kind="fetch", job_id="j2", idempotency_key="k2")
        b["status"] = "succeeded"
        c = new_ticket(kind="fetch", job_id="j3", idempotency_key="k3")
        c["status"] = "dead_letter"
        plan = plan_checkpoint_recovery(
            tickets=[a, b, c],
            completed_idempotency_keys=["k1"],
        )
        self.assertFalse(plan["executed"])
        # k1 idempotency hit + j2 succeeded → skip; j3 dead_letter
        self.assertEqual(plan["skip_count"], 2)
        self.assertEqual(plan["dead_letter_count"], 1)
        self.assertIsNotNone(plan["dlq_plan"])
        self.assertEqual(plan["dlq_plan"]["quarantine_count"], 1)
        self.assertIsNotNone(plan["lease_recovery"])
        self.assertFalse(plan["lease_recovery"]["executed"])
        self.assertEqual(plan["resume_count"], 0)

    def test_dir_loader(self):
        with tempfile.TemporaryDirectory() as td:
            t = new_ticket(kind="fetch", job_id="jx", idempotency_key="kx")
            Path(td, "jx.json").write_text(
                json.dumps(t), encoding="utf-8")
            plan = plan_from_ticket_dir(td)
            self.assertEqual(plan["resume_count"], 1)


if __name__ == "__main__":
    unittest.main()
