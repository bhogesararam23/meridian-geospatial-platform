#!/usr/bin/env python3
"""CAS retention policy — protect-sets and GC plan (no deletion)."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from meridian.archive import retention as R

ROOT = Path(__file__).resolve().parents[1]


class ArchiveRetentionTest(unittest.TestCase):
    def test_grace_floor(self):
        self.assertEqual(R.grace_from_retention_days(0), R.DEFAULT_GRACE_S)
        self.assertGreaterEqual(R.grace_from_retention_days(2), 2 * 86400)

    def test_build_protect_set_from_records(self):
        sha = "a" * 64
        doc = R.build_protect_set(records=[{"sha256": sha}])
        self.assertEqual(doc["protect_count"], 1)
        self.assertIn(sha, doc["protect"])

    def test_plan_gc_dry_only(self):
        sha = "b" * 64
        plan = R.plan_gc(
            retention_days=1,
            records=[{"payload_sha256": sha}],
            extra_shas=["c" * 64],
        )
        self.assertTrue(plan["dry_run"])
        self.assertFalse(plan["execute_allowed"])
        self.assertGreaterEqual(plan["min_age_s"], R.DEFAULT_GRACE_S)
        self.assertEqual(plan["protect_count"], 2)
        text = R.summarize_plan(plan)
        self.assertIn("dry-run", text.lower())
        self.assertIn("protect_count: 2", text)

    def test_catalogue_protect(self):
        with TemporaryDirectory() as td:
            cat = Path(td) / "cat.json"
            sha = "d" * 64
            cat.write_text(json.dumps({
                "artifacts": [{"kind": "mrgbin", "sha256": sha}],
            }) + "\n", encoding="utf-8")
            doc = R.build_protect_set(catalogue_path=str(cat))
            self.assertIn(sha, doc["protect"])

    def test_cli_retention_plan(self):
        out = subprocess.check_output(
            [
                sys.executable, "-m", "meridian", "archive", "retention-plan",
                "--retention-days", "1",
                "--text-report",
            ],
            cwd=str(ROOT),
            text=True,
        )
        self.assertIn("min_age_s", out)
        self.assertIn("execute_allowed", out)
        self.assertIn("dry-run", out.lower())


if __name__ == "__main__":
    unittest.main()
