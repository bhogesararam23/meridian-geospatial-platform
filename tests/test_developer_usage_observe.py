#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.developer.usage_observe import (  # noqa: E402
    gate_usage_dashboard,
    summarize_usage,
)


class DeveloperUsageObserveTest(unittest.TestCase):
    def test_summarize(self):
        out = summarize_usage([
            {"path": "/v1/search", "status": 200, "latency_ms": 12},
            {"path": "/v1/search", "status": 429, "latency_ms": 5},
            {"path": "/health", "status": 200, "latency_ms": 1},
        ])
        self.assertEqual(out["sample_count"], 3)
        self.assertEqual(out["error_count"], 1)
        self.assertFalse(out["traffic_invented"])
        search = next(p for p in out["paths"] if p["path"] == "/v1/search")
        self.assertEqual(search["count"], 2)
        self.assertEqual(search["errors"], 1)
        gate = gate_usage_dashboard(
            out, min_samples=3, evidence_refs=["cap/usage.json"])
        self.assertTrue(gate["allowed"])
        self.assertFalse(gate["published"])


if __name__ == "__main__":
    unittest.main()
