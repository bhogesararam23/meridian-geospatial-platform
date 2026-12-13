#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.query_cache_federation import (  # noqa: E402
    fold_federated_metrics,
    plan_federated_cache_keys,
)


class QueryCacheFederationTest(unittest.TestCase):
    def test_keys_and_metrics(self):
        plan = plan_federated_cache_keys(
            query_text="berlin",
            generation_ids=["de-1", "de-2"],
            lang="de",
        )
        self.assertEqual(plan["per_generation_count"], 2)
        self.assertEqual(plan["ttl_default"], 0)
        self.assertFalse(plan["ttl_changed"])
        self.assertFalse(plan["hit_rates_invented"])
        self.assertIsNotNone(plan["aggregate"])
        fold = fold_federated_metrics([
            {"kind": "search", "outcome": "hit"},
            {"kind": "search", "outcome": "miss"},
        ])
        self.assertFalse(fold["hit_rates_invented"])
        self.assertEqual(fold["summary"]["hit_rate"], 0.5)


if __name__ == "__main__":
    unittest.main()
