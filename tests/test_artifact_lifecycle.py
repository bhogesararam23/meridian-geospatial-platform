"""Routing artifact lifecycle checklist."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.artifact_lifecycle import (  # noqa: E402
    STAGES,
    advance_ready,
    checklist,
    ch_research_status,
    gc_protect_plan,
    run_hooks,
    stage_index,
)


class ArtifactLifecycleTest(unittest.TestCase):
    def test_fifteen_stages(self):
        self.assertEqual(len(STAGES), 15)
        self.assertEqual(STAGES[0], "source_generation")
        self.assertEqual(STAGES[-1], "retirement")

    def test_all_unknown_flagged(self):
        c = checklist(
            has_mrgbin=True,
            directionality_summary={"total": 10, "unknown": 10},
            structure_ok=True,
            published=True,
            verified=True,
        )
        self.assertTrue(c["directionality_verification"]["all_unknown"])
        self.assertIn("note", c["directionality_verification"])
        self.assertFalse(c["mrgbin02"])

    def test_overlay_marks_mrgovl01(self):
        c = checklist(has_overlay=True, registered=True)
        self.assertEqual(c["format"], "MRGOVL01")
        self.assertTrue(c["has_overlay"])
        self.assertTrue(c["content_hashing"])
        self.assertTrue(c["catalogue_registration"])
        self.assertFalse(c["mrgbin02"])

    def test_mralt_sidecar_marks_format(self):
        c = checklist(has_mralt=True, registered=True, verified=True)
        self.assertEqual(c["format"], "MRALT01")
        self.assertTrue(c["has_mralt"])
        self.assertTrue(c["binary_encoding"])
        self.assertTrue(c["content_hashing"])
        self.assertFalse(c["mrgbin02"])

    def test_integrity_folds_content_rehash(self):
        ok = checklist(verified=True, content_rehash_ok=True)
        self.assertTrue(ok["integrity_verification"]["ok"])
        self.assertTrue(ok["integrity_verification"]["content_rehash_ok"])
        bad = checklist(verified=True, content_rehash_ok=False)
        self.assertFalse(bad["integrity_verification"]["ok"])
        self.assertFalse(advance_ready(bad, "catalogue_registration"))

    def test_advance_blocked_by_false(self):
        c = checklist(structure_ok=False, has_mrgbin=False)
        self.assertFalse(advance_ready(c, "binary_encoding"))

    def test_hooks_stop_on_fail(self):
        calls = []

        def ok():
            calls.append("a")
            return {"ok": True}

        def bad():
            calls.append("b")
            return {"ok": False}

        def never():
            calls.append("c")
            return {"ok": True}

        rep = run_hooks({
            "normalization": ok,
            "validation": bad,
            "binary_encoding": never,
        })
        self.assertFalse(rep["ok"])
        self.assertEqual(calls, ["a", "b"])

    def test_ch_research_status_not_wired(self):
        s = ch_research_status(
            python_parity_ok=True, native_parity_ok=True)
        self.assertTrue(s["research_only"])
        self.assertFalse(s["wired_into_router"])
        self.assertIsNone(s["format_impact"])

    def test_gc_protect_plan_dry_run(self):
        sha = "a" * 64
        plan = gc_protect_plan(mrgbin_sha256=sha, retention_days=1)
        self.assertTrue(plan["dry_run"])
        self.assertFalse(plan["execute_allowed"])
        self.assertIn(sha, plan["protect"])
        self.assertEqual(plan["lifecycle"], "gc_protect_before_retirement")


if __name__ == "__main__":
    unittest.main()
