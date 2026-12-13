#!/usr/bin/env python3
"""Opt-in search QueryCache helpers (no PostGIS)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class SearchServerQueryCacheTest(unittest.TestCase):
    def test_disabled_by_default(self):
        from meridian.search import server as S
        with mock.patch.dict(os.environ, {"MERIDIAN_SEARCH_QUERY_CACHE_TTL": "0"},
                             clear=False):
            S.app.state._meridian_query_cache = None
            self.assertIsNone(S._query_cache())

    def test_enabled_returns_cache(self):
        from meridian.search import server as S
        with mock.patch.dict(os.environ, {
            "MERIDIAN_SEARCH_QUERY_CACHE_TTL": "15",
            "MERIDIAN_SEARCH_QUERY_CACHE_MAX": "32",
        }, clear=False):
            S.app.state._meridian_query_cache = None
            c = S._query_cache()
            self.assertIsNotNone(c)
            self.assertEqual(c.max_entries, 32)
            self.assertEqual(c.default_ttl_s, 15.0)
            S.app.state._meridian_query_cache = None


if __name__ == "__main__":
    unittest.main()
