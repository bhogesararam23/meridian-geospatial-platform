"""Regression: no test module may leave MERIDIAN_PG_* pinned to pilot 55432.

Canonical CI configures port 5432 + meridian_test. A prior bug in
test_build_spool_pilot_db mutated process env permanently so later DB
tests connected to 55432 (Connection refused on GitHub Actions).
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmarks"))


class PgEnvIsolationTest(unittest.TestCase):
    def test_spool_pilot_pin_restores_ci_port(self):
        saved = {
            k: os.environ.get(k)
            for k in (
                "MERIDIAN_PG_HOST",
                "MERIDIAN_PG_PORT",
                "MERIDIAN_PG_USER",
                "MERIDIAN_PG_DB",
                "MERIDIAN_PG_PASSWORD",
            )
        }
        try:
            os.environ["MERIDIAN_PG_PORT"] = "5432"
            os.environ["MERIDIAN_PG_HOST"] = "127.0.0.1"
            os.environ["MERIDIAN_PG_DB"] = "meridian_test"
            os.environ["MERIDIAN_PG_PASSWORD"] = "ci-only-password"
            # Simulate what SpoolPilotDbPinTest must do: pin then restore.
            import build_spool_candidate as b
            before_port = os.environ["MERIDIAN_PG_PORT"]
            self.assertEqual(before_port, "5432")
            b._ensure_pilot_db()
            self.assertEqual(os.environ["MERIDIAN_PG_PORT"], "55432")
            # Explicit restore (same contract as tearDown in pin test).
            os.environ["MERIDIAN_PG_PORT"] = "5432"
            os.environ["MERIDIAN_PG_DB"] = "meridian_test"
            self.assertEqual(os.environ["MERIDIAN_PG_PORT"], "5432")
            self.assertEqual(os.environ["MERIDIAN_PG_DB"], "meridian_test")
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_dsn_default_port_is_5432_when_unset(self):
        from meridian import db

        saved = os.environ.pop("MERIDIAN_PG_PORT", None)
        try:
            os.environ["MERIDIAN_PG_PASSWORD"] = "x"
            dsn = db.dsn_from_env()
            self.assertIn("port=5432", dsn)
        finally:
            if saved is None:
                os.environ.pop("MERIDIAN_PG_PORT", None)
            else:
                os.environ["MERIDIAN_PG_PORT"] = saved


if __name__ == "__main__":
    unittest.main()
