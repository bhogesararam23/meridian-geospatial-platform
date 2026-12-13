#!/usr/bin/env python3
"""Process-local rate-limit reservation hygiene (no Postgres)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.gateway import ratelimit as RL  # noqa: E402


class RatelimitPurgeStaleTest(unittest.TestCase):
    def tearDown(self):
        RL.clear_reservations()

    def test_purge_removes_old_window_buckets(self):
        RL.clear_reservations()
        current = int(RL._window_start().timestamp())
        with RL._RESERVE_LOCK:
            RL._RESERVE[("k", "tiles", current - 60)] = 4
            RL._RESERVE[("k", "tiles", current)] = 2
        rep = RL.purge_stale_reservations()
        self.assertEqual(rep["removed"], 1)
        self.assertEqual(rep["units_held"], 2)
        self.assertEqual(rep["bucket_count"], 1)


if __name__ == "__main__":
    unittest.main()
