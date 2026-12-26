"""NL operator pipeline must refuse pytest-truncatable database names."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.geo0015_nl_pipeline import _refuse_pilot  # noqa: E402


class NlPipelineGuardTest(unittest.TestCase):
    def _run(self, db: str, port: str = "55435"):
        env = {
            "MERIDIAN_PG_DB": db,
            "MERIDIAN_PG_PORT": port,
        }
        with mock.patch.dict(os.environ, env, clear=False):
            _refuse_pilot()

    def test_refuses_pilot(self):
        with self.assertRaises(SystemExit):
            self._run("meridian", "55432")

    def test_refuses_pytest_truncatable_name(self):
        with self.assertRaises(SystemExit):
            self._run("meridian_nl_test")

    def test_allows_e2e_name(self):
        self._run("meridian_nl_e2e")


if __name__ == "__main__":
    unittest.main()
