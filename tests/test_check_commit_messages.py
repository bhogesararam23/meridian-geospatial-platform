#!/usr/bin/env python3
"""Unit tests for scripts/check_commit_messages.py (no git required for --message)."""
from __future__ import annotations

import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_commit_messages.py"


def _load():
    spec = importlib.util.spec_from_file_location("check_commit_messages", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class CommitMessageConventionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = _load()

    def test_accepts_geo_task_id(self):
        self.assertEqual(
            self.mod.classify_subject("feat(GEO-0014): add integration fixture"),
            "ok",
        )

    def test_accepts_campaign_id(self):
        self.assertEqual(
            self.mod.classify_subject("docs(GEO-C02): retrospective Campaign 02 packet"),
            "ok",
        )

    def test_accepts_issue_id(self):
        self.assertEqual(
            self.mod.classify_subject("fix(#44): cut antimeridian geometries"),
            "ok",
        )

    def test_rejects_scope_without_task_id(self):
        self.assertEqual(
            self.mod.classify_subject("feat(routing): compose directionality scoring"),
            "bad",
        )

    def test_rejects_missing_parens(self):
        self.assertEqual(self.mod.classify_subject("feat add something"), "bad")

    def test_skips_merge_subjects(self):
        self.assertEqual(
            self.mod.classify_subject("Merge pull request #130 from someone/branch"),
            "merge",
        )

    def test_warn_mode_exits_zero_on_bad(self):
        code = self.mod.main(["--message", "feat(routing): no task id"])
        self.assertEqual(code, 0)

    def test_strict_mode_exits_one_on_bad(self):
        code = self.mod.main(["--message", "feat(routing): no task id", "--strict"])
        self.assertEqual(code, 1)

    def test_strict_mode_exits_zero_on_ok(self):
        code = self.mod.main(
            ["--message", "docs(GEO-C03): add packet", "--strict"]
        )
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
