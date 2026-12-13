#!/usr/bin/env python3
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire import job_protocol as JP  # noqa: E402


class JobProtocolTest(unittest.TestCase):
    def test_lifecycle_retry_and_dlq(self):
        t = JP.new_ticket(kind="fetch", payload={"url": "file://x"},
                          max_attempts=2, retry_budget_s=60.0)
        self.assertEqual(t["protocol"], JP.PROTOCOL_VERSION)
        self.assertTrue(JP.validate_ticket(t)["ok"])
        t = JP.mark_leased(t, "w1", ttl_s=10.0)
        self.assertEqual(t["status"], "leased")
        t = JP.mark_running(t)
        self.assertEqual(t["attempt"], 1)
        t = JP.mark_failed(t, "net")
        self.assertEqual(t["status"], "retry_wait")
        t = JP.mark_leased(t, "w1")
        t = JP.mark_running(t)
        t = JP.mark_failed(t, "net2")
        self.assertEqual(t["status"], "dead_letter")
        with tempfile.TemporaryDirectory() as td:
            dlq = Path(td) / "dlq.ndjson"
            r = JP.append_dead_letter(dlq, t)
            self.assertTrue(r["ok"])
            self.assertEqual(len(dlq.read_text(encoding="utf-8").splitlines()), 1)

    def test_cancel_and_succeed(self):
        t = JP.new_ticket(kind="hash", max_attempts=3)
        t = JP.request_cancel(t)
        self.assertEqual(t["status"], "cancelled")
        t2 = JP.new_ticket(kind="hash", job_id="j2")
        t2 = JP.mark_leased(t2, "w")
        t2 = JP.mark_running(t2)
        t2 = JP.mark_succeeded(t2, artifact_refs=["sha256:abc"])
        self.assertEqual(t2["status"], "succeeded")
        self.assertEqual(t2["artifact_refs"], ["sha256:abc"])

    def test_write_read(self):
        with tempfile.TemporaryDirectory() as td:
            t = JP.new_ticket(kind="fetch", dataset_id="geonames")
            path = Path(td) / "job.json"
            self.assertTrue(JP.write_ticket(path, t)["ok"])
            loaded = JP.read_ticket(path)
            self.assertTrue(loaded["ok"])
            self.assertEqual(loaded["ticket"]["job_id"], t["job_id"])


if __name__ == "__main__":
    unittest.main()
