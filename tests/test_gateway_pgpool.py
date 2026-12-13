#!/usr/bin/env python3
"""Bounded gateway pool + usage buffer (#10)."""
from __future__ import annotations

import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.gateway.pgpool import GatewayPool, UsageBuffer  # noqa: E402


class PoolTest(unittest.TestCase):
    def test_reuses_connection(self):
        n = {"c": 0}

        def fac():
            n["c"] += 1
            return MagicMock(name=f"c{n['c']}")

        p = GatewayPool(fac, size=2)
        a = p.acquire()
        p.release(a)
        b = p.acquire()
        self.assertIs(a, b)
        self.assertEqual(n["c"], 1)
        p.release(b)

    def test_bound_blocks_third(self):
        p = GatewayPool(MagicMock, size=2)
        a = p.acquire()
        b = p.acquire()
        held = []

        def extra():
            try:
                p.acquire(timeout=0.05)
                held.append("got")
            except RuntimeError:
                held.append("exhausted")

        t = threading.Thread(target=extra)
        t.start()
        t.join()
        self.assertEqual(held, ["exhausted"])
        p.release(a)
        p.release(b)

    def test_discard_opens_new(self):
        n = {"c": 0}

        def fac():
            n["c"] += 1
            m = MagicMock()
            return m

        p = GatewayPool(fac, size=1)
        a = p.acquire()
        p.release(a, discard=True)
        b = p.acquire()
        self.assertIsNot(a, b)
        self.assertEqual(n["c"], 2)
        p.release(b)


class UsageBufferTest(unittest.TestCase):
    def test_flush_uses_one_checkout(self):
        conn = MagicMock()
        fac = MagicMock(return_value=conn)
        p = GatewayPool(fac, size=1)
        buf = UsageBuffer(p, batch=10, interval=0.05)
        recorded = []

        def rec(c, **kw):
            recorded.append((c, kw))

        buf.record = rec
        buf.start()
        try:
            buf.enqueue(key_id="k", key_prefix="p", family="tiles",
                        method="GET", path="/v1/tiles/x", status=200,
                        duration_ms=3)
            buf.enqueue(key_id="k", key_prefix="p", family="tiles",
                        method="GET", path="/v1/tiles/y", status=200,
                        duration_ms=4)
            for _ in range(40):
                if len(recorded) >= 2:
                    break
                threading.Event().wait(0.05)
            self.assertEqual(len(recorded), 2)
            self.assertTrue(all(c is conn for c, _ in recorded))
            self.assertEqual(fac.call_count, 1)
        finally:
            buf.stop()


if __name__ == "__main__":
    unittest.main()
