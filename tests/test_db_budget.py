#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.db_budget import ConnectionBudget  # noqa: E402


class DbBudgetTest(unittest.TestCase):
    def test_exhaustion(self):
        b = ConnectionBudget(limit=2)
        self.assertTrue(b.try_acquire())
        self.assertTrue(b.try_acquire())
        self.assertFalse(b.try_acquire())
        snap = b.snapshot()
        self.assertEqual(snap["open"], 2)
        self.assertEqual(snap["rejected"], 1)
        b.release()
        self.assertTrue(b.try_acquire())

    def test_slot_context(self):
        b = ConnectionBudget(limit=1)
        with b.slot():
            self.assertEqual(b.open_count, 1)
            with self.assertRaises(RuntimeError):
                with b.slot():
                    pass
        self.assertEqual(b.open_count, 0)


if __name__ == "__main__":
    unittest.main()
