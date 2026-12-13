"""Multi-process file lease manager for acquire workers."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.leases import FileLeaseManager  # noqa: E402


class AcquireLeasesTest(unittest.TestCase):
    def test_exclusive_acquire_and_release(self):
        with tempfile.TemporaryDirectory() as td:
            mgr = FileLeaseManager(td, default_ttl_s=60)
            a = mgr.try_acquire("ticket-1", "worker-a")
            self.assertTrue(a["ok"])
            b = mgr.try_acquire("ticket-1", "worker-b")
            self.assertFalse(b["ok"])
            self.assertEqual(b["status"], "busy")
            rel = mgr.release("ticket-1", "worker-a")
            self.assertTrue(rel["ok"])
            c = mgr.try_acquire("ticket-1", "worker-b")
            self.assertTrue(c["ok"])

    def test_expired_lease_reclaimed(self):
        with tempfile.TemporaryDirectory() as td:
            mgr = FileLeaseManager(td, default_ttl_s=0.01)
            a = mgr.try_acquire("k", "owner-1", ttl_s=0.01)
            self.assertTrue(a["ok"])
            import time
            time.sleep(0.05)
            b = mgr.try_acquire("k", "owner-2", ttl_s=30)
            self.assertTrue(b["ok"])
            self.assertEqual(b["status"], "acquired")

    def test_renew_requires_owner(self):
        with tempfile.TemporaryDirectory() as td:
            mgr = FileLeaseManager(td)
            mgr.try_acquire("k", "a")
            bad = mgr.renew("k", "b")
            self.assertFalse(bad["ok"])
            good = mgr.renew("k", "a")
            self.assertTrue(good["ok"])

    def test_cleanup_expired(self):
        with tempfile.TemporaryDirectory() as td:
            mgr = FileLeaseManager(td)
            mgr.try_acquire("live", "a", ttl_s=3600)
            mgr.try_acquire("dead", "a", ttl_s=0.01)
            import time
            time.sleep(0.05)
            rep = mgr.cleanup_expired()
            self.assertEqual(rep["removed_count"], 1)
            self.assertEqual(rep["kept"], 1)

    def test_run_with_heartbeat(self):
        with tempfile.TemporaryDirectory() as td:
            mgr = FileLeaseManager(td, default_ttl_s=60)

            def work():
                return {"n": 1}

            rep = mgr.run_with_heartbeat("job-1", "w1", work, ttl_s=60)
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["result"], {"n": 1})
            self.assertGreaterEqual(rep["renewals"], 1)
            # Lease released after completion
            again = mgr.try_acquire("job-1", "w2")
            self.assertTrue(again["ok"])


if __name__ == "__main__":
    unittest.main()
