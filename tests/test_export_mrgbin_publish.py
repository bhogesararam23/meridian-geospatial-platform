#!/usr/bin/env python3
"""Regression: export_mrgbin.py --publish must import os (#68)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from test_routing_package import _write_pkg  # noqa: E402


class ExportMrgbinPublishTest(unittest.TestCase):
    def test_os_is_imported(self):
        from benchmarks import export_mrgbin as ex
        self.assertTrue(hasattr(ex, "os"))
        self.assertTrue(hasattr(ex.os, "environ"))

    def test_publish_with_store_root(self):
        from benchmarks import export_mrgbin as ex

        with tempfile.TemporaryDirectory() as td:
            pkg = _write_pkg(Path(td) / "tiny.mrgpkg.json.gz")
            out = Path(td) / "tiny.mrgbin"
            store = Path(td) / "cas"
            argv = [
                "export_mrgbin.py",
                "--package", str(pkg),
                "--out", str(out),
                "--publish",
                "--store-root", str(store),
            ]
            with patch.object(sys, "argv", argv):
                rc = ex.main()
            self.assertEqual(rc, 0)
            self.assertTrue(out.is_file())
            self.assertGreater(out.stat().st_size, 8)

    def test_publish_env_branch_does_not_nameerror(self):
        """`--publish` without `--store-root` used to NameError on os.environ."""
        import os
        from benchmarks import export_mrgbin as ex

        with tempfile.TemporaryDirectory() as td:
            pkg = _write_pkg(Path(td) / "tiny.mrgpkg.json.gz")
            out = Path(td) / "tiny.mrgbin"
            store = Path(td) / "cas"
            argv = [
                "export_mrgbin.py",
                "--package", str(pkg),
                "--out", str(out),
                "--publish",
            ]
            env = {**os.environ, "MERIDIAN_STORE": f"local://{store.as_posix()}"}
            with patch.object(sys, "argv", argv), patch.dict(os.environ, env, clear=False):
                rc = ex.main()
            self.assertEqual(rc, 0)
            self.assertTrue(out.is_file())


if __name__ == "__main__":
    unittest.main()
