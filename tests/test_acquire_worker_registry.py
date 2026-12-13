#!/usr/bin/env python3
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.worker_registry import WorkerRegistry  # noqa: E402


class WorkerRegistryTest(unittest.TestCase):
    def test_register_heartbeat_expire_purge(self):
        with tempfile.TemporaryDirectory() as td:
            reg = WorkerRegistry(td, default_ttl_s=30.0)
            r = reg.register("w1", capabilities=["hash", "fetch"], ttl_s=10.0)
            self.assertTrue(r["ok"])
            live = reg.list_workers(now=r["heartbeat_at"] + 1.0)
            self.assertEqual(live["live_count"], 1)
            self.assertEqual(live["live"][0]["worker_id"], "w1")
            reg.heartbeat("w1", ttl_s=10.0)
            stale = reg.list_workers(now=r["heartbeat_at"] + 100.0)
            self.assertEqual(stale["live_count"], 0)
            self.assertEqual(stale["stale_count"], 1)
            dry = reg.purge_stale(now=r["heartbeat_at"] + 100.0, dry_run=True)
            self.assertEqual(dry["stale_count"], 1)
            self.assertTrue(Path(dry["would_remove"][0]).is_file())
            gone = reg.purge_stale(now=r["heartbeat_at"] + 100.0, dry_run=False)
            self.assertEqual(len(gone["removed"]), 1)
            self.assertFalse(Path(gone["removed"][0]).exists())

    def test_unregister(self):
        with tempfile.TemporaryDirectory() as td:
            reg = WorkerRegistry(td)
            reg.register("w2")
            u = reg.unregister("w2")
            self.assertTrue(u["removed"])
            self.assertEqual(reg.list_workers()["live_count"], 0)


if __name__ == "__main__":
    unittest.main()
