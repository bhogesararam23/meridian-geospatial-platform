#!/usr/bin/env python3
"""Search federation pool (#58) — reuse without connect() per region."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian import db as dbmod  # noqa: E402
from meridian.search import service as search_svc  # noqa: E402


class _StubConn:
    def __init__(self, name: str = "c"):
        self.name = name
        self.closed = False
        self.configs: list[str] = []

    class info:
        transaction_status = 0

    def execute(self, sql, params=None):
        if "statement_timeout" in sql:
            self.configs.append(params[0])

    def rollback(self):
        pass

    def close(self):
        self.closed = True


class SearchFederationPoolTest(unittest.TestCase):
    def tearDown(self):
        dbmod.reset_search_federation_pool_for_tests()
        os.environ.pop("MERIDIAN_SEARCH_STATEMENT_TIMEOUT_MS", None)
        os.environ.pop("MERIDIAN_SEARCH_FEDERATION_WORKERS", None)

    def test_parallel_fanout_does_not_connect_per_region(self):
        n = {"c": 0}

        def fac():
            n["c"] += 1
            return _StubConn(f"c{n['c']}")

        pool = dbmod.ProcessLocalPool(fac, size=2)
        dbmod._SEARCH_FED_POOL = pool

        def fn(conn, q, *, generation_id, **kw):
            return {"results": [{"name": generation_id, "score": 1}],
                    "warnings": [], "query": q}

        svc = search_svc.SearchService(_StubConn("main"))
        with mock.patch.dict(os.environ,
                             {"MERIDIAN_SEARCH_FEDERATION_WORKERS": "3"}):
            with mock.patch.object(dbmod, "connect") as connect_fn:
                parts = svc._query_regions(fn, ["a", "b", "c"], ("q",), {})
        self.assertEqual(len(parts), 3)
        connect_fn.assert_not_called()
        self.assertLess(n["c"], 3)
        self.assertGreaterEqual(n["c"], 1)

    def test_default_statement_timeout_is_nonzero(self):
        os.environ.pop("MERIDIAN_SEARCH_STATEMENT_TIMEOUT_MS", None)
        self.assertEqual(search_svc._statement_timeout_ms(),
                         search_svc.DEFAULT_STATEMENT_TIMEOUT_MS)

    def test_sequential_path_sets_statement_timeout_on_caller_conn(self):
        main = _StubConn("main")
        main.info.transaction_status = 2  # in txn -> sequential fan-out

        def fn(conn, q, *, generation_id, **kw):
            return {"results": [], "warnings": [], "query": q}

        svc = search_svc.SearchService(main)
        with mock.patch.dict(os.environ,
                             {"MERIDIAN_SEARCH_STATEMENT_TIMEOUT_MS": "5000"}):
            svc._query_regions(fn, ["r1"], ("q",), {})
        self.assertEqual(main.configs, ["5000"])


if __name__ == "__main__":
    unittest.main()