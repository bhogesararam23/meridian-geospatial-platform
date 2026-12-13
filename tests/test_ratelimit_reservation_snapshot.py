"""Process-local rate-limit reservation snapshot (no database)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.gateway import ratelimit  # noqa: E402


class ReservationSnapshotTest(unittest.TestCase):
    def tearDown(self):
        ratelimit.clear_reservations()
        os.environ.pop("MERIDIAN_RATELIMIT_RESERVE", None)

    def test_empty_by_default(self):
        ratelimit.clear_reservations()
        snap = ratelimit.reservation_snapshot()
        self.assertEqual(snap["bucket_count"], 0)
        self.assertEqual(snap["units_held"], 0)
        self.assertEqual(snap["buckets"], {})

    def test_reports_stashed_units(self):
        ratelimit.clear_reservations()
        os.environ["MERIDIAN_RATELIMIT_RESERVE"] = "8"
        # Inject a local bucket as check_and_increment would.
        with ratelimit._RESERVE_LOCK:
            ratelimit._RESERVE[("kid", "tiles", 1_700_000_000)] = 5
        snap = ratelimit.reservation_snapshot()
        self.assertEqual(snap["reserve_size"], 8)
        self.assertEqual(snap["bucket_count"], 1)
        self.assertEqual(snap["units_held"], 5)
        self.assertIn("kid|tiles|1700000000", snap["buckets"])


if __name__ == "__main__":
    unittest.main()
