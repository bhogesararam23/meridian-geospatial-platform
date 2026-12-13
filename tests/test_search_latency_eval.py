#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.latency_eval import summarize_latencies  # noqa: E402


class SearchLatencyEvalTest(unittest.TestCase):
    def test_summarize(self):
        out = summarize_latencies([
            {"kind": "autocomplete", "latency_ms": 12},
            {"kind": "autocomplete", "latency_ms": 40},
            {"kind": "search", "latency_ms": 80, "ok": False},
        ], budget_ms=30)
        self.assertEqual(out["sample_count"], 3)
        self.assertEqual(out["error_count"], 1)
        ac = next(k for k in out["kinds"] if k["kind"] == "autocomplete")
        self.assertEqual(ac["over_budget_count"], 1)


if __name__ == "__main__":
    unittest.main()
