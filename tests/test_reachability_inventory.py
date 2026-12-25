"""Tests for scripts/reachability_inventory.py."""
from __future__ import annotations

import ast
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "reachability_inventory.py"
ALLOWLIST = ROOT / "scripts" / "reachability_allowlist.txt"


def _load_inventory_script():
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location("reachability_inventory", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class ResolveImports(unittest.TestCase):
    def test_relative_from_cli(self):
        ri = _load_inventory_script()
        node = ast.parse("from .acquire.downloader import DownloadError").body[0]
        self.assertEqual(
            ri.resolve_import_from("meridian.cli", node),
            ["meridian.acquire.downloader.DownloadError"],
        )

    def test_absolute_meridian_db(self):
        ri = _load_inventory_script()
        node = ast.parse("from meridian.db import connect").body[0]
        self.assertEqual(
            ri.resolve_import_from("meridian.cli", node),
            ["meridian.db.connect"],
        )

    def test_from_import_in_non_meridian_file_counts(self):
        """scripts/ files have no current_module; absolute from-imports must
        still register their target module (#195 reachability gate)."""
        ri = _load_inventory_script()
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "tool.py"
            path.write_text(
                "from meridian.raster.s2_offset import resolve_s2_offset\n",
                encoding="utf-8",
            )
            targets = ri.extract_meridian_targets(
                path, None, {"meridian.raster.s2_offset"}
            )
        self.assertIn("meridian.raster.s2_offset", targets)


class InventorySmoke(unittest.TestCase):
    def test_summary_matches_audit_scale(self):
        ri = _load_inventory_script()
        inv = ri.build_inventory()
        t = inv["totals"]
        self.assertGreaterEqual(t["module_count"], 300)
        self.assertGreaterEqual(t["reachable_module_count"], 140)
        self.assertGreaterEqual(t["unreachable_module_count"], 150)
        reach_frac = t["reachable_loc"] / max(t["total_loc"], 1)
        self.assertGreater(reach_frac, 0.65)
        self.assertLess(reach_frac, 0.75)

    def test_orphans_subset_of_unreachable(self):
        ri = _load_inventory_script()
        inv = ri.build_inventory()
        orphans = [
            m["module"]
            for m in inv["modules"]
            if not m["reachable_from_entrypoint"]
            and m["non_test_importer_count"] == 0
        ]
        unreachable = [
            m["module"] for m in inv["modules"] if not m["reachable_from_entrypoint"]
        ]
        self.assertTrue(set(orphans) <= set(unreachable))
        self.assertEqual(
            len(orphans), inv["totals"]["unreachable_no_non_test_importer_count"]
        )


class CliIntegration(unittest.TestCase):
    def test_check_passes_with_committed_allowlist(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--check"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"])

    def test_allowlist_covers_all_orphans(self):
        ri = _load_inventory_script()
        allow = ri.load_allowlist(ALLOWLIST)
        inv = ri.build_inventory()
        orphans = {
            m["module"]
            for m in inv["modules"]
            if not m["reachable_from_entrypoint"]
            and m["non_test_importer_count"] == 0
        }
        self.assertEqual(orphans, allow)


if __name__ == "__main__":
    unittest.main()