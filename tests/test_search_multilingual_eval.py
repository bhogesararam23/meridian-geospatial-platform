#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.multilingual_eval import (  # noqa: E402
    evaluate_multilingual_suite,
)


class MultilingualEvalTest(unittest.TestCase):
    def test_fixture_mrr(self):
        out = evaluate_multilingual_suite([
            {
                "case_id": "de1",
                "query": "berlin",
                "language": "de",
                "expected_ids": ["p1"],
                "ranked_ids": ["p1", "p2"],
            },
            {
                "case_id": "en1",
                "query": "berlin",
                "language": "en",
                "expected_ids": ["p1"],
                "ranked_ids": ["p2", "p1"],
            },
        ])
        self.assertFalse(out["translations_invented"])
        self.assertFalse(out["live_ab"])
        self.assertEqual(out["language_count"], 2)
        self.assertGreater(out["suite"]["mrr"], 0)


if __name__ == "__main__":
    unittest.main()
