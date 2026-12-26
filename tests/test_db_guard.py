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


_PG_KEYS = (
    "MERIDIAN_PG_HOST",
    "MERIDIAN_PG_PORT",
    "MERIDIAN_PG_USER",
    "MERIDIAN_PG_DB",
    "MERIDIAN_PG_PASSWORD",
)


def _pg_env_snapshot() -> dict[str, str | None]:
    return {k: os.environ.get(k) for k in _PG_KEYS}


def _restore_pg_env(snap: dict[str, str | None]) -> None:
    for k, v in snap.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


class DsnFromEnvQuotingTest(unittest.TestCase):
    """DSN values with libpq metacharacters must round-trip via conninfo_to_dict."""

    def setUp(self):
        self._saved = _pg_env_snapshot()
        os.environ.setdefault("MERIDIAN_PG_HOST", "127.0.0.1")
        os.environ.setdefault("MERIDIAN_PG_PORT", "5432")
        os.environ.setdefault("MERIDIAN_PG_USER", "meridian")
        os.environ.setdefault("MERIDIAN_PG_DB", "meridian")

    def tearDown(self):
        _restore_pg_env(self._saved)

    def _assert_password_roundtrip(self, password: str) -> None:
        import psycopg
        from meridian import db

        os.environ["MERIDIAN_PG_PASSWORD"] = password
        parsed = psycopg.conninfo.conninfo_to_dict(db.dsn_from_env())
        self.assertEqual(parsed.get("password"), password)

    def test_password_space(self):
        self._assert_password_roundtrip("pa ss word")

    def test_password_single_quote(self):
        self._assert_password_roundtrip("pa'ss")

    def test_password_backslash(self):
        self._assert_password_roundtrip(r"pa\ss")

    def test_password_equals_hash(self):
        self._assert_password_roundtrip("p=a#ss")

    def test_password_unicode(self):
        self._assert_password_roundtrip("päßwörd")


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

    def test_refuses_operator_e2e_name(self):
        """Operator live-stack databases must not be truncatable by pytest."""
        conn = _FakeConn("meridian_nl_e2e")
        with self.assertRaises(RuntimeError):
            assert_scratch_db(conn)
        with self.assertRaises(RuntimeError):
            truncate_canonical(conn)
        self.assertFalse(any("TRUNCATE" in q for q in conn.executed))

    def test_allows_explicit_override(self):
        os.environ["MERIDIAN_SCRATCH_OK"] = "1"
        try:
            self.assertEqual(assert_scratch_db(_FakeConn("meridian")),
                             "meridian")
        finally:
            del os.environ["MERIDIAN_SCRATCH_OK"]


if __name__ == "__main__":
    unittest.main()
