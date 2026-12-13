#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.quota_plan import plan_source_quotas  # noqa: E402


class QuotaPlanTest(unittest.TestCase):
    def test_caps(self):
        plan = plan_source_quotas(
            [
                {"dataset_id": "geonames", "max_inflight": 3},
                {"dataset_id": "tiger", "max_inflight": 10},
            ],
            global_inflight=8,
            default_per_source=2,
        )
        self.assertEqual(plan["source_count"], 2)
        self.assertEqual(plan["sum_source_caps"], 13)
        self.assertEqual(plan["effective_global_cap"], 8)


if __name__ == "__main__":
    unittest.main()
