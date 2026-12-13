"""Unit: build_spool_candidate pins pilot PostGIS env."""
from __future__ import annotations
import os
import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmarks"))

class SpoolPilotDbPinTest(unittest.TestCase):
    def test_ensure_pilot_db_overrides_deploy_port(self):
        import build_spool_candidate as b
        os.environ["MERIDIAN_PG_PORT"] = "55433"
        os.environ["MERIDIAN_PG_HOST"] = "10.0.0.1"
        os.environ["MERIDIAN_PG_PASSWORD"] = "already-set"
        b._ensure_pilot_db()
        self.assertEqual(os.environ["MERIDIAN_PG_PORT"], "55432")
        self.assertEqual(os.environ["MERIDIAN_PG_HOST"], "127.0.0.1")
        self.assertEqual(os.environ["MERIDIAN_PG_DB"], "meridian")
        self.assertEqual(os.environ["MERIDIAN_PG_PASSWORD"], "already-set")

if __name__ == "__main__":
    unittest.main()
