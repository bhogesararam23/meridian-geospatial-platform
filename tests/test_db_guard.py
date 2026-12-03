#!/usr/bin/env python3
"""Regression: destructive DB-test helpers must refuse non-scratch
databases (GEO-0008 incident — a truncate erased pilot state)."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_util import assert_scratch_db, truncate_canonical  # noqa: E402


class _FakeConn:
    def __init__(self, name):
        self._name = name
        self.executed = []

    def execute(self, q, params=None):
        self.executed.append(q)
        if "current_database" in q:
            return _FakeResult(self._name)
        return _FakeResult(None)

    def commit(self):
        pass


class _FakeResult:
    def __init__(self, v):
        self._v = v

    def fetchone(self):
        return (self._v,)


class ScratchGuardTest(unittest.TestCase):
    def test_refuses_production_name(self):
        conn = _FakeConn("meridian")
        with self.assertRaises(RuntimeError):
            assert_scratch_db(conn)
        with self.assertRaises(RuntimeError):
            truncate_canonical(conn)
        # nothing destructive was issued
        self.assertFalse(any("TRUNCATE" in q for q in conn.executed))

    def test_allows_test_name(self):
        self.assertEqual(assert_scratch_db(_FakeConn("meridian_test")),
                         "meridian_test")

    def test_allows_explicit_override(self):
        os.environ["MERIDIAN_SCRATCH_OK"] = "1"
        try:
            self.assertEqual(assert_scratch_db(_FakeConn("meridian")),
                             "meridian")
        finally:
            del os.environ["MERIDIAN_SCRATCH_OK"]


if __name__ == "__main__":
    unittest.main()
