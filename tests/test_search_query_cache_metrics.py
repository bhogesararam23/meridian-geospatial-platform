#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.query_cache_metrics import (  # noqa: E402
    gate_cache_enablement,
    summarize_cache_samples,
)


class QueryCacheMetricsTest(unittest.TestCase):
    def test_summarize_and_gate(self):
        samples = (
            [{"kind": "autocomplete", "outcome": "hit"} for _ in range(30)]
            + [{"kind": "autocomplete", "outcome": "miss"} for _ in range(10)]
            + [{"kind": "search", "outcome": "bypass"} for _ in range(5)]
        )
        summary = summarize_cache_samples(samples)
        self.assertEqual(summary["ttl_default"], 0)
        self.assertFalse(summary["invented_timings"])
        self.assertAlmostEqual(summary["hit_rate"], 0.75)
        gate = gate_cache_enablement(
            summary, min_samples=40, evidence_refs=["cap/de.json"])
        self.assertTrue(gate["allowed"])
        self.assertTrue(gate["ttl_default_remains_zero"])


if __name__ == "__main__":
    unittest.main()
