#!/usr/bin/env python3
"""Unit tests for the >1 MiB tracked-file guard (#41)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_docs  # noqa: E402


class TrackedFileSizeGuardTest(unittest.TestCase):
    def test_flags_oversize_outside_allowlist(self):
        mib = 1024 * 1024
        bad = check_docs.oversized_tracked_paths([
            ("data/roadpilot/tl_2025_10003_roads.zip", 2 * mib),
            ("docs/api/openapi.json", 3 * mib),
            ("benchmarks/results/foo.json", 3 * mib),
            ("README.md", 100),
        ])
        self.assertEqual(bad, [("data/roadpilot/tl_2025_10003_roads.zip", 2 * mib)])

    def test_empty_when_all_allowed_or_small(self):
        self.assertEqual(
            check_docs.oversized_tracked_paths([
                ("docs/api/openapi.json", 5 * 1024 * 1024),
                ("tiny.txt", 10),
            ]),
            [],
        )


if __name__ == "__main__":
    unittest.main()
