#!/usr/bin/env python3
"""Regression tests for tests.db_util harness behavior (issue #24)."""
from __future__ import annotations

import importlib
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))


class DbUtilImportSafetyTest(unittest.TestCase):
    def test_import_does_not_call_migrate(self):
        env = os.environ.copy()
        env.setdefault("MERIDIAN_PG_PASSWORD", "import-probe")
        env["MERIDIAN_PG_HOST"] = "127.0.0.1"
        env["MERIDIAN_PG_PORT"] = "1"
        env["MERIDIAN_PG_DB"] = "meridian_test"
        code = """
import sys
from pathlib import Path
from unittest import mock
ROOT = Path({root!r})
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
with mock.patch("meridian.db.migrate") as migrate:
    if "tests.db_util" in sys.modules:
        del sys.modules["tests.db_util"]
    if "db_util" in sys.modules:
        del sys.modules["db_util"]
    import db_util  # noqa: F401
    migrate.assert_not_called()
""".format(root=str(ROOT))
        proc = subprocess.run(
            [sys.executable, "-c", code],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            cwd=str(ROOT),
        )
        self.assertEqual(
            proc.returncode, 0,
            msg=f"stdout={proc.stdout}\nstderr={proc.stderr}")


class DbUtilRequireDbTest(unittest.TestCase):
    def setUp(self):
        self._saved = {
            k: os.environ.get(k)
            for k in (
                "MERIDIAN_PG_PORT",
                "MERIDIAN_PG_PASSWORD",
                "MERIDIAN_PG_DB",
                "MERIDIAN_PG_HOST",
                "MERIDIAN_REQUIRE_DB",
                "MERIDIAN_PG_OPTIONAL",
            )
        }
        os.environ["MERIDIAN_PG_HOST"] = "127.0.0.1"
        os.environ["MERIDIAN_PG_PORT"] = "1"
        os.environ["MERIDIAN_PG_PASSWORD"] = "probe-only"
        os.environ["MERIDIAN_PG_DB"] = "meridian_test"
        os.environ.pop("MERIDIAN_PG_OPTIONAL", None)

    def tearDown(self):
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        for mod in ("tests.db_util", "db_util"):
            sys.modules.pop(mod, None)

    def test_require_db_fails_not_skips(self):
        os.environ["MERIDIAN_REQUIRE_DB"] = "1"
        import db_util

        importlib.reload(db_util)
        with self.assertRaises(RuntimeError):
            db_util._assert_pg_available()

    def test_optional_skips_not_fails(self):
        os.environ["MERIDIAN_PG_OPTIONAL"] = "1"
        import db_util

        importlib.reload(db_util)
        with self.assertRaises(unittest.SkipTest):
            db_util._assert_pg_available()

    def test_migrate_scratch_schema_checks_scratch(self):
        import db_util

        importlib.reload(db_util)
        fake = mock.MagicMock()
        fake.execute.return_value.fetchone.return_value = ("meridian",)
        with mock.patch.object(db_util, "pg_available", return_value=(True, "")):
            with mock.patch("meridian.db.connect", return_value=fake):
                with self.assertRaises(RuntimeError):
                    db_util.migrate_scratch_schema()
                fake.close.assert_called()


if __name__ == "__main__":
    unittest.main()