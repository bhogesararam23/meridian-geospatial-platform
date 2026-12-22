#!/usr/bin/env python3
"""Tests for offline/DB/CI test-mode documentation checks (#147)."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_docs.py"


def _load_check_docs():
    spec = importlib.util.spec_from_file_location("check_docs_147", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class TestModeDocsCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = _load_check_docs()

    def test_repo_docs_pass_test_mode_check(self):
        self.assertEqual(self.mod.check_test_mode_docs(ROOT), [])

    def test_missing_env_var_fails_check(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "docs" / "public").mkdir(parents=True)
            (tmp / "README.md").write_text("MERIDIAN_PG_OPTIONAL=1\n", encoding="utf-8")
            (tmp / "CONTRIBUTING.md").write_text(
                "MERIDIAN_PG_OPTIONAL MERIDIAN_REQUIRE_DB\n", encoding="utf-8"
            )
            (tmp / "docs/public/GETTING_STARTED.md").write_text(
                "no env vars here\n", encoding="utf-8"
            )
            errs = self.mod.check_test_mode_docs(tmp)
            self.assertEqual(len(errs), 3, errs)
            self.assertTrue(any("README.md" in e and "MERIDIAN_REQUIRE_DB" in e for e in errs))
            self.assertTrue(any("GETTING_STARTED.md" in e and "MERIDIAN_PG_OPTIONAL" in e for e in errs))
            self.assertTrue(any("GETTING_STARTED.md" in e and "MERIDIAN_REQUIRE_DB" in e for e in errs))

    def test_offline_wrappers_exist_and_set_env(self):
        sh = (ROOT / "scripts/test_offline.sh").read_text(encoding="utf-8")
        ps1 = (ROOT / "scripts/test_offline.ps1").read_text(encoding="utf-8")
        self.assertIn("MERIDIAN_PG_OPTIONAL=1", sh)
        self.assertIn("pytest", sh)
        self.assertIn("MERIDIAN_PG_OPTIONAL", ps1)
        self.assertIn("pytest", ps1)


if __name__ == "__main__":
    unittest.main()
