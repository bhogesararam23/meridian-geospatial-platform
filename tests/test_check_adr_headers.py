#!/usr/bin/env python3
"""Tests for ADR header format / status vocabulary checks (#40)."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_docs.py"

README = """# Architecture Decision Records

## Status vocabulary

- **proposed** — not binding.
- **accepted** — binding; must name authority.
- **deferred** — postponed.
- **rejected** — declined.
- **superseded** — replaced.
- **deprecated** — no longer recommended.
"""


def _load_check_docs():
    spec = importlib.util.spec_from_file_location("check_docs_40", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def _make_root(files: dict[str, str]) -> Path:
    tmp = Path(tempfile.mkdtemp())
    adr = tmp / "decisions" / "adr"
    adr.mkdir(parents=True)
    (adr / "README.md").write_text(README, encoding="utf-8")
    for name, body in files.items():
        (adr / name).write_text(body, encoding="utf-8")
    return tmp


GOOD_PROPOSED = """# ADR-0001 — Test

- **Status:** proposed
- **Date:** 2026-12-02
- **Decision owner:** Meridian architecture (GEO-0001)

## Context
"""


class AdrHeaderCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = _load_check_docs()

    def test_repo_adrs_pass(self):
        self.assertEqual(self.mod.check_adr_headers(ROOT), [])

    def test_canonical_proposed_passes(self):
        root = _make_root({"ADR-0001-test.md": GOOD_PROPOSED})
        self.assertEqual(self.mod.check_adr_headers(root), [])

    def test_non_bullet_status_fails(self):
        body = GOOD_PROPOSED.replace(
            "- **Status:** proposed", "Status: proposed (GEO-0001, 2026-12-02)"
        )
        root = _make_root({"ADR-0001-test.md": body})
        errs = self.mod.check_adr_headers(root)
        self.assertTrue(any("bullet format" in e for e in errs), errs)

    def test_free_text_status_value_fails(self):
        body = GOOD_PROPOSED.replace(
            "- **Status:** proposed",
            "- **Status:** accepted for tile-build processing only",
        )
        root = _make_root({"ADR-0001-test.md": body})
        errs = self.mod.check_adr_headers(root)
        self.assertTrue(any("single vocabulary word" in e for e in errs), errs)

    def test_unknown_status_fails(self):
        body = GOOD_PROPOSED.replace(
            "- **Status:** proposed", "- **Status:** partially decided"
        )
        # 'partially decided' is two words -> format error; also check vocab path
        root = _make_root({"ADR-0001-test.md": body})
        errs = self.mod.check_adr_headers(root)
        self.assertTrue(errs, "expected errors for non-vocabulary status")

    def test_single_word_non_vocab_status_fails(self):
        body = GOOD_PROPOSED.replace(
            "- **Status:** proposed", "- **Status:** brainstormed"
        )
        root = _make_root({"ADR-0001-test.md": body})
        errs = self.mod.check_adr_headers(root)
        self.assertTrue(any("not in vocabulary" in e for e in errs), errs)

    def test_accepted_requires_named_authority(self):
        no_owner = GOOD_PROPOSED.replace(
            "- **Status:** proposed", "- **Status:** accepted"
        ).replace(
            "- **Decision owner:** Meridian architecture (GEO-0001)\n", ""
        )
        root = _make_root({"ADR-0001-test.md": no_owner})
        errs = self.mod.check_adr_headers(root)
        self.assertTrue(any("authority" in e for e in errs), errs)

    def test_accepted_with_pending_owner_fails(self):
        pending = GOOD_PROPOSED.replace(
            "- **Status:** proposed", "- **Status:** accepted"
        ).replace(
            "Meridian architecture (GEO-0001)", "pending (owner review)"
        )
        root = _make_root({"ADR-0001-test.md": pending})
        errs = self.mod.check_adr_headers(root)
        self.assertTrue(any("authority" in e for e in errs), errs)

    def test_accepted_with_owner_passes(self):
        ok = GOOD_PROPOSED.replace(
            "- **Status:** proposed", "- **Status:** accepted"
        )
        root = _make_root({"ADR-0001-test.md": ok})
        self.assertEqual(self.mod.check_adr_headers(root), [])

    def test_scope_field_is_allowed(self):
        scoped = GOOD_PROPOSED.replace(
            "- **Status:** proposed",
            "- **Status:** accepted\n- **Scope:** tile-build processing only",
        )
        root = _make_root({"ADR-0001-test.md": scoped})
        self.assertEqual(self.mod.check_adr_headers(root), [])

    def test_missing_status_fails(self):
        body = GOOD_PROPOSED.replace("- **Status:** proposed\n", "")
        root = _make_root({"ADR-0001-test.md": body})
        errs = self.mod.check_adr_headers(root)
        self.assertTrue(any("exactly one" in e for e in errs), errs)


if __name__ == "__main__":
    unittest.main()
