#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.archive import gc_report as G  # noqa: E402


class GcReportTest(unittest.TestCase):
    def test_format_dry_run(self):
        result = {
            "ok": True,
            "dry_run": True,
            "min_age_s": 3600,
            "candidate_count": 1,
            "deleted_count": 0,
            "protected_skipped_count": 1,
            "too_young_count": 0,
            "candidates": [{
                "sha256": "a" * 64,
                "size_bytes": 12,
                "age_s": 9000,
            }],
            "protected_skipped": ["b" * 64],
            "too_young": [],
            "deleted": [],
            "errors": [],
        }
        text = G.format_gc_report(result)
        self.assertIn("DRY-RUN", text)
        self.assertIn("a" * 64, text)
        self.assertIn("protected", text)
        summary = G.summarize_gc(result)
        self.assertEqual(summary["candidate_bytes"], 12)
        self.assertIn("would_delete", summary)


if __name__ == "__main__":
    unittest.main()
