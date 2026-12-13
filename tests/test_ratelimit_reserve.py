#!/usr/bin/env python3
"""Rate-limit reservation batching (MERIDIAN_RATELIMIT_RESERVE).

Preserves ADR-0015 shared Postgres counter: local buckets only hold
units already claimed in the database.
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_util import requires_pg, fresh_conn, assert_scratch_db  # noqa: E402
from meridian.gateway import auth, ratelimit  # noqa: E402


@requires_pg
class RateLimitReserveTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        assert_scratch_db(self.conn)
        self.conn.execute("TRUNCATE api_rate_counters, api_usage_events,"
                          " api_keys CASCADE")
        self.conn.commit()
        ratelimit.clear_reservations()
        created = auth.create_key(
            self.conn, actor="rl-reserve", scopes=["map:read"],
            environment="dev", rate_limit_rpm=100)
        self.conn.commit()
        self.kid = created["key_id"]

    def tearDown(self):
        ratelimit.clear_reservations()
        os.environ.pop("MERIDIAN_RATELIMIT_RESERVE", None)
        self.conn.close()

    def _count(self) -> int:
        row = self.conn.execute(
            "SELECT coalesce(sum(count),0) FROM api_rate_counters"
            " WHERE key_id=%s", (self.kid,)).fetchone()
        return int(row[0])

    def test_default_one_write_per_request(self):
        os.environ["MERIDIAN_RATELIMIT_RESERVE"] = "1"
        for i in range(3):
            ok, used, _ = ratelimit.check_and_increment(
                self.conn, self.kid, "tiles", 10)
            self.assertTrue(ok)
            self.assertEqual(used, i + 1)
        self.assertEqual(self._count(), 3)

    def test_reserve1_denied_does_not_inflate_counter(self):
        """Denied requests refund so db_count stays at the limit (vs
        historical behaviour that left every 429 in the counter)."""
        os.environ["MERIDIAN_RATELIMIT_RESERVE"] = "1"
        for _ in range(5):
            ratelimit.check_and_increment(self.conn, self.kid, "tiles", 3)
        # Three allowed; further denials refunded
        self.assertEqual(self._count(), 3)
        ok, used, retry = ratelimit.check_and_increment(
            self.conn, self.kid, "tiles", 3)
        self.assertFalse(ok)
        self.assertEqual(used, 3)
        self.assertGreaterEqual(retry, 1)
        self.assertEqual(self._count(), 3)

    def test_reserve_batches_writes(self):
        os.environ["MERIDIAN_RATELIMIT_RESERVE"] = "4"
        # First call claims 4; next 3 are local
        results = [ratelimit.check_and_increment(
            self.conn, self.kid, "tiles", 100) for _ in range(4)]
        self.assertTrue(all(r[0] for r in results))
        self.assertEqual(self._count(), 4)
        # Fifth call claims another 4
        ok, _, _ = ratelimit.check_and_increment(
            self.conn, self.kid, "tiles", 100)
        self.assertTrue(ok)
        self.assertEqual(self._count(), 8)

    def test_reserve_respects_limit(self):
        os.environ["MERIDIAN_RATELIMIT_RESERVE"] = "5"
        # limit 3: first claim should allow 3 total then deny
        allowed = 0
        denied = 0
        for _ in range(6):
            ok, _, _ = ratelimit.check_and_increment(
                self.conn, self.kid, "search", 3)
            if ok:
                allowed += 1
            else:
                denied += 1
        self.assertEqual(allowed, 3)
        self.assertGreaterEqual(denied, 1)
        # DB count must not sit above the limit after refunds
        self.assertLessEqual(self._count(), 3)

    def test_two_workers_share_counter(self):
        """Two logical workers (separate local buckets) share Postgres."""
        os.environ["MERIDIAN_RATELIMIT_RESERVE"] = "2"
        # Simulate worker A
        with mock.patch.object(ratelimit, "_RESERVE", {}):
            a_ok = sum(
                1 for _ in range(2)
                if ratelimit.check_and_increment(
                    self.conn, self.kid, "tiles", 3)[0])
        # Fresh local map = other worker
        ratelimit.clear_reservations()
        b_results = [
            ratelimit.check_and_increment(self.conn, self.kid, "tiles", 3)
            for _ in range(3)]
        b_ok = sum(1 for ok, _, _ in b_results if ok)
        # Combined allows at most 3
        self.assertLessEqual(a_ok + b_ok, 3)
        self.assertLessEqual(self._count(), 3)


if __name__ == "__main__":
    unittest.main()
