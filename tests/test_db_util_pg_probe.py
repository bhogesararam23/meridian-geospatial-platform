#!/usr/bin/env python3
"""db_util.pg_available must fail fast when Postgres is unreachable."""
from __future__ import annotations

import os
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))


class DbUtilPgProbeTest(unittest.TestCase):
    def test_pg_available_fails_fast_on_closed_port(self):
        # Force a closed local port so the probe cannot succeed.
        old = {
            "MERIDIAN_PG_PORT": os.environ.get("MERIDIAN_PG_PORT"),
            "MERIDIAN_PG_PASSWORD": os.environ.get("MERIDIAN_PG_PASSWORD"),
            "MERIDIAN_PG_DB": os.environ.get("MERIDIAN_PG_DB"),
            "MERIDIAN_PG_HOST": os.environ.get("MERIDIAN_PG_HOST"),
        }
        os.environ["MERIDIAN_PG_HOST"] = "127.0.0.1"
        os.environ["MERIDIAN_PG_PORT"] = "1"  # privileged/closed
        os.environ["MERIDIAN_PG_PASSWORD"] = "probe-only"
        os.environ["MERIDIAN_PG_DB"] = "meridian_test"
        try:
            # Import after env is set so we call the function directly.
            import db_util
            t0 = time.perf_counter()
            ok, why = db_util.pg_available(connect_timeout_s=1)
            elapsed = time.perf_counter() - t0
            self.assertFalse(ok)
            self.assertTrue(why)
            self.assertLess(
                elapsed, 5.0,
                f"pg_available hung for {elapsed:.1f}s — connect_timeout broken")
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
