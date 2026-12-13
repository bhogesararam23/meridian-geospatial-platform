#!/usr/bin/env python3
from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.leases import FileLeaseManager  # noqa: E402


class LeaseInventoryTest(unittest.TestCase):
    def test_inventory_separates_live_and_expired(self):
        with tempfile.TemporaryDirectory() as td:
            mgr = FileLeaseManager(td)
            mgr.try_acquire("live", "a", ttl_s=3600)
            mgr.try_acquire("dead", "a", ttl_s=0.01)
            time.sleep(0.05)
            inv = mgr.inventory()
            self.assertEqual(inv["live_count"], 1)
            self.assertEqual(inv["expired_count"], 1)
            self.assertEqual(inv["live"][0]["key"], "live")
            self.assertEqual(inv["expired"][0]["key"], "dead")
            # Inventory must not delete.
            self.assertEqual(len(list(Path(td).glob("*.lease"))), 2)


if __name__ == "__main__":
    unittest.main()
