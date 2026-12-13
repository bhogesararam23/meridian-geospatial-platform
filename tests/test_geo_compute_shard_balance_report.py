#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute.shard_balance_report import (  # noqa: E402
    report_shard_balance,
)


class ShardBalanceReportTest(unittest.TestCase):
    def test_report(self):
        out = report_shard_balance(
            plan={"shards": [
                {"region_count": 10},
                {"region_count": 12},
            ]},
        )
        self.assertFalse(out["h3_replaced_xyz"])
        self.assertFalse(out["planet_materialized"])
        self.assertEqual(out["summary"]["shard_count"], 2)
        self.assertEqual(out["summary"]["spread"], 2)


if __name__ == "__main__":
    unittest.main()
