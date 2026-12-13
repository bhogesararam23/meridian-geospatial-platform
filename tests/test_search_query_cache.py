#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.query_cache import QueryCache, normalize_cache_key  # noqa: E402


class QueryCacheTest(unittest.TestCase):
    def test_hit_miss_ttl_lru(self):
        k1 = normalize_cache_key(kind="search", query="Wilmington")
        k2 = normalize_cache_key(kind="search", query="wilmington")
        self.assertEqual(k1, k2)
        c = QueryCache(max_entries=2, default_ttl_s=10.0)
        self.assertIsNone(c.get(k1, now=0.0))
        c.put(k1, {"hits": [1]}, now=0.0)
        self.assertEqual(c.get(k1, now=1.0)["hits"], [1])
        self.assertIsNone(c.get(k1, now=11.0))
        c.put("a", 1, now=20.0, ttl_s=5.0)
        c.put("b", 2, now=20.0, ttl_s=5.0)
        c.put("c", 3, now=20.0, ttl_s=5.0)
        self.assertIsNone(c.get("a", now=21.0))
        self.assertEqual(c.get("c", now=21.0), 3)
        self.assertGreater(c.stats()["hits"], 0)


if __name__ == "__main__":
    unittest.main()
