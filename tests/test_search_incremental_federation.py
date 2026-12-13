#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.incremental_federation import (  # noqa: E402
    plan_incremental_federation,
)


class IncrementalFederationTest(unittest.TestCase):
    def test_plan(self):
        out = plan_incremental_federation(
            available_regions=[{
                "generation_id": "de-1",
                "countries": ["DE"],
                "bbox": [5.0, 47.0, 16.0, 55.0],
            }],
            upsert_entity_ids=["e1", "e2"],
            delete_entity_ids=["e0"],
            countries=["DE"],
        )
        self.assertFalse(out["executed"])
        self.assertFalse(out["entity_ids_invented"])
        self.assertFalse(out["index_written"])
        self.assertGreaterEqual(out["plan_count"], 1)


if __name__ == "__main__":
    unittest.main()
