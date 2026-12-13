#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.query_latency_compose import compose_query_latency  # noqa: E402


class QueryLatencyComposeTest(unittest.TestCase):
    def test_no_invented_timings(self):
        out = compose_query_latency(
            latency_samples=[
                {"kind": "search", "latency_ms": 12.0, "ok": True},
                {"kind": "search", "latency_ms": 18.0, "ok": True},
            ],
            cache_samples=[
                {"kind": "search", "outcome": "hit"},
                {"kind": "search", "outcome": "miss"},
            ],
        )
        self.assertFalse(out["timings_invented"])
        self.assertFalse(out["live_ab"])
        self.assertEqual(out["ttl_default"], 0)
        self.assertIsNotNone(out["cache"])


if __name__ == "__main__":
    unittest.main()
