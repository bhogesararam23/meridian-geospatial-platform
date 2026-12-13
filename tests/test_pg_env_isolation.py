"""Regression: no test module may leave MERIDIAN_PG_* poisoned for CI.

Canonical CI configures port 5432 + meridian_test + ci-only-password.
Prior bugs: (1) spool pilot pin left port 55432; (2) dsn helper tests
overwrote MERIDIAN_PG_PASSWORD without restore → auth failures mid-suite.
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmarks"))

_PG_KEYS = (
    "MERIDIAN_PG_HOST",
    "MERIDIAN_PG_PORT",
    "MERIDIAN_PG_USER",
    "MERIDIAN_PG_DB",
    "MERIDIAN_PG_PASSWORD",
)


def _snapshot() -> dict[str, str | None]:
    return {k: os.environ.get(k) for k in _PG_KEYS}


def _restore(snap: dict[str, str | None]) -> None:
    for k, v in snap.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


class PgEnvIsolationTest(unittest.TestCase):
    def setUp(self):
        self._saved = _snapshot()

    def tearDown(self):
        _restore(self._saved)

    def test_spool_pilot_pin_restores_ci_port(self):
        os.environ["MERIDIAN_PG_PORT"] = "5432"
        os.environ["MERIDIAN_PG_HOST"] = "127.0.0.1"
        os.environ["MERIDIAN_PG_DB"] = "meridian_test"
        os.environ["MERIDIAN_PG_PASSWORD"] = "ci-only-password"
        import build_spool_candidate as b
        prev = b._ensure_pilot_db()
        self.assertEqual(os.environ["MERIDIAN_PG_PORT"], "55432")
        b._restore_pg_env(prev)
        self.assertEqual(os.environ["MERIDIAN_PG_PORT"], "5432")
        self.assertEqual(os.environ["MERIDIAN_PG_DB"], "meridian_test")
        self.assertEqual(os.environ["MERIDIAN_PG_PASSWORD"], "ci-only-password")

    def test_dsn_default_port_is_5432_when_unset(self):
        from meridian import db

        os.environ.pop("MERIDIAN_PG_PORT", None)
        os.environ["MERIDIAN_PG_PASSWORD"] = "x"
        dsn = db.dsn_from_env()
        self.assertIn("port=5432", dsn)
        # tearDown restores password — must not leave "x" for later DB tests.


if __name__ == "__main__":
    unittest.main()
