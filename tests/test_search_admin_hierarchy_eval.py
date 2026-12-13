#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.admin_hierarchy_eval import (  # noqa: E402
    evaluate_admin_hierarchy_suite,
)


class AdminHierarchyEvalTest(unittest.TestCase):
    def test_fixture_mrr(self):
        out = evaluate_admin_hierarchy_suite([
            {
                "case_id": "a1",
                "admin_codes": ["DE", "DE-BE"],
                "expected_ids": ["p1"],
                "ranked_ids": ["p1", "p2"],
            },
        ])
        self.assertFalse(out["membership_invented"])
        self.assertFalse(out["translations_invented"])
        self.assertEqual(out["suite"]["mrr"], 1.0)


if __name__ == "__main__":
    unittest.main()
