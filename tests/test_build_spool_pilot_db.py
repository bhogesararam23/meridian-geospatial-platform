"""Unit: build_spool_candidate pins pilot PostGIS env without leaking."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmarks"))


class SpoolPilotDbPinTest(unittest.TestCase):
    def setUp(self):
        import build_spool_candidate as b

        self._b = b
        self._saved = {
            k: os.environ.get(k)
            for k in (
                "MERIDIAN_PG_HOST",
                "MERIDIAN_PG_PORT",
                "MERIDIAN_PG_USER",
                "MERIDIAN_PG_DB",
                "MERIDIAN_PG_PASSWORD",
            )
        }

    def tearDown(self):
        self._b._restore_pg_env(self._saved)

    def test_ensure_pilot_db_overrides_deploy_port(self):
        os.environ["MERIDIAN_PG_PORT"] = "55433"
        os.environ["MERIDIAN_PG_HOST"] = "10.0.0.1"
        os.environ["MERIDIAN_PG_PASSWORD"] = "already-set"
        prev = self._b._ensure_pilot_db()
        self.assertEqual(os.environ["MERIDIAN_PG_PORT"], "55432")
        self.assertEqual(os.environ["MERIDIAN_PG_HOST"], "127.0.0.1")
        self.assertEqual(os.environ["MERIDIAN_PG_DB"], "meridian")
        self.assertEqual(os.environ["MERIDIAN_PG_PASSWORD"], "already-set")
        self.assertEqual(prev["MERIDIAN_PG_PORT"], "55433")

    def test_restore_helper_undoes_pin(self):
        os.environ["MERIDIAN_PG_PORT"] = "5432"
        os.environ["MERIDIAN_PG_DB"] = "meridian_test"
        os.environ["MERIDIAN_PG_PASSWORD"] = "ci-only-password"
        prev = self._b._ensure_pilot_db()
        self.assertEqual(os.environ["MERIDIAN_PG_PORT"], "55432")
        self._b._restore_pg_env(prev)
        self.assertEqual(os.environ["MERIDIAN_PG_PORT"], "5432")
        self.assertEqual(os.environ["MERIDIAN_PG_DB"], "meridian_test")


if __name__ == "__main__":
    unittest.main()
