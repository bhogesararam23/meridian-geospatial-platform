#!/usr/bin/env python3
"""integration_bootstrap refuses pilot DB names/ports (#GEO-0014)."""
from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_SPEC = importlib.util.spec_from_file_location(
    "integration_bootstrap",
    ROOT / "scripts" / "integration_bootstrap.py",
)
_MOD = importlib.util.module_from_spec(_SPEC)
assert _SPEC.loader is not None
_SPEC.loader.exec_module(_MOD)


class BootstrapGuardTest(unittest.TestCase):
    def test_rejects_non_test_db(self):
        with patch.dict(os.environ, {"MERIDIAN_PG_DB": "meridian",
                                     "MERIDIAN_PG_PORT": "55434"}, clear=False):
            with self.assertRaises(SystemExit) as cm:
                _MOD._refuse_pilot()
        self.assertIn("test", str(cm.exception))

    def test_rejects_pilot_port(self):
        with patch.dict(os.environ, {
            "MERIDIAN_PG_DB": "meridian_integration_test",
            "MERIDIAN_PG_PORT": "55432",
            "MERIDIAN_PG_HOST": "127.0.0.1",
        }, clear=False):
            with self.assertRaises(SystemExit) as cm:
                _MOD._refuse_pilot()
        self.assertIn("55432", str(cm.exception))

    def test_allows_integration_test_db(self):
        with patch.dict(os.environ, {
            "MERIDIAN_PG_DB": "meridian_integration_test",
            "MERIDIAN_PG_PORT": "55434",
            "MERIDIAN_PG_HOST": "127.0.0.1",
        }, clear=False):
            _MOD._refuse_pilot()


if __name__ == "__main__":
    unittest.main()
