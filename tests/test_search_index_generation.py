#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.index_generation import (  # noqa: E402
    plan_search_index_generation,
)


class SearchIndexGenerationTest(unittest.TestCase):
    def test_incremental_dirty_only(self):
        plan = plan_search_index_generation(
            regions=[
                {"region_id": "eu", "document_count": 10},
                {"region_id": "us", "dirty": True, "document_count": 5},
            ],
            languages=["en", "de"],
            incremental=True,
        )
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["documents_invented"])
        ids = {j["region_id"] for j in plan["jobs"]}
        self.assertEqual(ids, {"us"})


if __name__ == "__main__":
    unittest.main()
