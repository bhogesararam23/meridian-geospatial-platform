#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire import job_protocol as JP  # noqa: E402
from meridian.acquire.job_bridge import (  # noqa: E402
    prepare_scheduler_batch,
    scheduler_ticket_from_job,
)


class JobBridgeTest(unittest.TestCase):
    def test_flatten_and_refuse(self):
        j = JP.new_ticket(
            kind="fetch",
            dataset_id="geonames",
            payload={"url": "file://x"},
        )
        st = scheduler_ticket_from_job(j)
        self.assertEqual(st["dataset_id"], "geonames")
        self.assertEqual(st["url"], "file://x")
        self.assertEqual(st["lease_key"], j["idempotency_key"])

        cancelled = JP.request_cancel(JP.new_ticket(kind="hash"))
        with self.assertRaises(ValueError):
            scheduler_ticket_from_job(cancelled)

        batch = prepare_scheduler_batch([j, cancelled])
        self.assertEqual(batch["ready_count"], 1)
        self.assertEqual(batch["refused_count"], 1)


if __name__ == "__main__":
    unittest.main()
