#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.entity_resolve_eval import (  # noqa: E402
    evaluate_entity_resolution_suite,
)


class EntityResolveEvalTest(unittest.TestCase):
    def test_ranked_ids_path(self):
        out = evaluate_entity_resolution_suite([
            {
                "case_id": "e1",
                "expected_ids": ["x"],
                "ranked_ids": ["x", "y"],
            },
        ])
        self.assertFalse(out["membership_invented"])
        self.assertFalse(out["merges_invented"])
        self.assertEqual(out["suite"]["mrr"], 1.0)


if __name__ == "__main__":
    unittest.main()
