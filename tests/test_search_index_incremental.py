#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.index_incremental import (  # noqa: E402
    plan_incremental_index,
    plan_index_invalidate,
)


class SearchIndexIncrementalTest(unittest.TestCase):
    def test_plan_batches_and_noop_deletes(self):
        plan = plan_incremental_index(
            generation_id="g1",
            upsert_entity_ids=["a", "b", "a", "c"],
            delete_entity_ids=["b", "z"],
            previous_entity_ids=["a", "b", "d"],
            max_batch=2,
        )
        self.assertFalse(plan["executed"])
        self.assertEqual(plan["upsert_count"], 3)  # deduped a,b,c
        # b upserted so not deleted; z not in previous → noop
        self.assertEqual(plan["delete_count"], 0)
        self.assertEqual(plan["noop_delete_count"], 1)
        self.assertEqual(plan["growth_count"], 1)  # c
        self.assertEqual(plan["refresh_count"], 2)  # a,b
        self.assertEqual(len(plan["upsert_batches"]), 2)

    def test_delete_without_previous(self):
        plan = plan_incremental_index(
            generation_id="g1",
            delete_entity_ids=["x", "y"],
        )
        self.assertEqual(plan["delete_count"], 2)
        self.assertEqual(plan["noop_delete_count"], 0)

    def test_invalidate_requires_reason(self):
        with self.assertRaises(ValueError):
            plan_index_invalidate(generation_ids=["g1"], reason="")
        inv = plan_index_invalidate(
            generation_ids=["g1", "g2"], reason="generation_activated")
        self.assertFalse(inv["completed"])
        self.assertEqual(len(inv["actions"]), 3)


if __name__ == "__main__":
    unittest.main()
