#!/usr/bin/env python3
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire import job_protocol as JP  # noqa: E402
from meridian.acquire.failure_inject import (  # noqa: E402
    run_with_retries,
    wrap_worker,
)


class FailureInjectTest(unittest.TestCase):
    def test_retry_then_dlq(self):
        t = JP.new_ticket(kind="fetch", max_attempts=2, retry_budget_s=60.0,
                          job_id="inj-1")

        def ok(_):
            return {"artifact_refs": ["sha256:" + "a" * 64]}

        failing = wrap_worker(ok, fail_job_ids=["inj-1"])
        with tempfile.TemporaryDirectory() as td:
            dlq = Path(td) / "dlq.ndjson"
            rep = run_with_retries(t, failing, dlq_path=str(dlq))
            self.assertFalse(rep["ok"])
            self.assertEqual(t["status"], "dead_letter")
            self.assertEqual(len(dlq.read_text(encoding="utf-8").splitlines()), 1)

    def test_succeeds_without_inject(self):
        t = JP.new_ticket(kind="hash", max_attempts=2, job_id="ok-1")
        rep = run_with_retries(t, lambda _: {"ok": True})
        self.assertTrue(rep["ok"])
        self.assertEqual(t["status"], "succeeded")


if __name__ == "__main__":
    unittest.main()
