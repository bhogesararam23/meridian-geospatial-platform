#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.quota_enforce import plan_and_filter  # noqa: E402


class AcquireQuotaEnforceTest(unittest.TestCase):
    def test_defers_when_source_full(self):
        tickets = [
            {"job_id": "1", "dataset_id": "a"},
            {"job_id": "2", "dataset_id": "a"},
            {"job_id": "3", "dataset_id": "b"},
        ]
        out = plan_and_filter(
            tickets,
            sources=[{"dataset_id": "a", "max_inflight": 1},
                     {"dataset_id": "b", "max_inflight": 2}],
            global_inflight=8,
            inflight_by_dataset={"a": 1},
        )
        self.assertEqual(out["filter"]["accepted_count"], 1)  # only b
        self.assertEqual(out["filter"]["deferred_count"], 2)  # both a


if __name__ == "__main__":
    unittest.main()
