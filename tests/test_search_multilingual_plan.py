#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.multilingual_plan import (  # noqa: E402
    merge_lang_rankings,
    plan_language_fanout,
)


class SearchMultilingualPlanTest(unittest.TestCase):
    def test_fanout_and_merge(self):
        plan = plan_language_fanout(
            query_lang="de",
            available_langs=["en", "de", "fr", "it", "es"],
            max_langs=3,
        )
        self.assertEqual(plan["langs"][0], "de")
        self.assertTrue(plan["truncated"])
        merged = merge_lang_rankings(
            per_lang={
                "de": [{"entity_id": "1", "name": "München", "score": 0.8}],
                "en": [{"entity_id": "1", "name": "Munich", "score": 0.7},
                       {"entity_id": "2", "name": "Munich Area", "score": 0.4}],
            },
            prefer_lang="de",
            limit=5,
        )
        self.assertEqual(merged["matches"][0]["entity_id"], "1")
        self.assertEqual(merged["matches"][0]["lang"], "de")


if __name__ == "__main__":
    unittest.main()
