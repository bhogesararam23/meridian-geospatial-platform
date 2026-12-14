#!/usr/bin/env python3
"""Bounded gateway pool + usage buffer (#10)."""
from __future__ import annotations

import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.gateway.pgpool import GatewayPool, UsageBuffer  # noqa: E402


class _StubConn:
    """Plain connection stub — not unittest.mock (which the pool discards)."""

    def __init__(self, name: str = "c"):
        self.name = name
        self.closed = False
        self.rolled_back = False
        self.committed = False

    def close(self) -> None:
        self.closed = True

    def rollback(self) -> None:
        self.rolled_back = True

    def commit(self) -> None:
        self.committed = True


class PoolTest(unittest.TestCase):
    def test_reuses_connection(self):
        n = {"c": 0}

        def fac():
            n["c"] += 1
            return _StubConn(name=f"c{n['c']}")

        p = GatewayPool(fac, size=2)
        a = p.acquire()
        p.release(a)
        b = p.acquire()
        self.assertIs(a, b)
        self.assertEqual(n["c"], 1)
        self.assertTrue(a.rolled_back)
        p.release(b)

    def test_bound_blocks_third(self):
        p = GatewayPool(_StubConn, size=2)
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
            return _StubConn(name=f"c{n['c']}")

        p = GatewayPool(fac, size=1)
        a = p.acquire()
        p.release(a, discard=True)
        b = p.acquire()
        self.assertIsNot(a, b)
        self.assertEqual(n["c"], 2)
        self.assertTrue(a.closed)
        p.release(b)

    def test_mock_module_auto_discard(self):
        """Connections from unittest.mock must not enter the idle list."""
        from unittest.mock import MagicMock

        n = {"c": 0}

        def fac():
            n["c"] += 1
            return MagicMock(name=f"m{n['c']}")

        p = GatewayPool(fac, size=1)
        a = p.acquire()
        p.release(a)  # auto-discard because MagicMock
        b = p.acquire()
        self.assertIsNot(a, b)
        self.assertEqual(n["c"], 2)
        p.release(b)


class UsageBufferTest(unittest.TestCase):
    def test_flush_uses_one_checkout(self):
        conn = _StubConn("usage")
        n = {"c": 0}

        def fac():
            n["c"] += 1
            return conn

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
            self.assertEqual(n["c"], 1)
            self.assertTrue(conn.committed)
        finally:
            buf.stop()


if __name__ == "__main__":
    unittest.main()
