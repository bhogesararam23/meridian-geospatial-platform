#!/usr/bin/env python3
"""Drain middleware unit check without Postgres."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class DrainMiddlewareTest(unittest.TestCase):
    def test_drain_gate_rejects_when_draining(self):
        from meridian.gateway import drain, server
        import asyncio

        drain.clear_drain()
        drain.begin_drain()

        async def _call():
            req = mock.Mock()
            req.url.path = "/v1/system/version"
            return await server.drain_gate(req, mock.AsyncMock())

        try:
            resp = asyncio.run(_call())
            self.assertEqual(resp.status_code, 503)
            self.assertEqual(resp.body, resp.body)  # materialize
            self.assertIn(b"draining", resp.body)
        finally:
            drain.clear_drain()

    def test_health_allowed_while_draining(self):
        from meridian.gateway import drain, server
        import asyncio

        drain.begin_drain()
        nxt = mock.AsyncMock(return_value="ok")

        async def _call():
            req = mock.Mock()
            req.url.path = "/health"
            return await server.drain_gate(req, nxt)

        try:
            out = asyncio.run(_call())
            self.assertEqual(out, "ok")
            nxt.assert_awaited()
        finally:
            drain.clear_drain()


if __name__ == "__main__":
    unittest.main()
