#!/usr/bin/env python3
"""429 Retry-After and X-RateLimit-* headers (#8)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_ENV = {
    "MERIDIAN_GATEWAY_AUTH": "on",
    "MERIDIAN_ADMIN_TOKEN": "op-secret",
}


class RateLimitHeadersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from meridian.gateway import server as gw
        cls.gw = gw
        cls.client = TestClient(gw.app)

    def setUp(self):
        self.gw.POOL.drain_idle()

    def test_429_sets_retry_after_and_remaining_zero(self):
        key = {"key_id": "k", "prefix": "mrk_d_aaaaaa",
               "rate_limit_rpm": 600}
        conn = MagicMock()
        with patch.dict(os.environ, _ENV, clear=False), \
             patch.object(self.gw, "connect", return_value=conn), \
             patch.object(self.gw.auth, "extract_key",
                          return_value="mrk_d_" + ("A" * 40)), \
             patch.object(self.gw.auth, "verify_key", return_value=key), \
             patch.object(self.gw.ratelimit, "check_and_increment",
                          return_value=(False, 600, 42)):
            r = self.client.get("/v1/system/version")
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.headers.get("Retry-After"), "42")
        self.assertEqual(r.headers.get("X-RateLimit-Limit"), "600")
        self.assertEqual(r.headers.get("X-RateLimit-Remaining"), "0")
        self.assertEqual(r.json()["error"]["retry_after"], 42)

    def test_success_sets_limit_and_remaining(self):
        key = {"key_id": "k", "prefix": "mrk_d_aaaaaa",
               "rate_limit_rpm": 100}
        conn = MagicMock()
        with patch.dict(os.environ, _ENV, clear=False), \
             patch.object(self.gw, "connect", return_value=conn), \
             patch.object(self.gw.auth, "extract_key",
                          return_value="mrk_d_" + ("A" * 40)), \
             patch.object(self.gw.auth, "verify_key", return_value=key), \
             patch.object(self.gw.auth, "should_touch", return_value=False), \
             patch.object(self.gw.ratelimit, "check_and_increment",
                          return_value=(True, 7, 0)), \
             patch.object(self.gw.ratelimit, "record_usage"):
            r = self.client.get("/v1/system/version")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("X-RateLimit-Limit"), "100")
        self.assertEqual(r.headers.get("X-RateLimit-Remaining"), "93")

    def test_cors_exposes_rate_headers(self):
        mw = None
        for m in self.gw.app.user_middleware:
            if m.cls.__name__ == "CORSMiddleware":
                mw = m
                break
        self.assertIsNotNone(mw)
        exposed = {h.lower() for h in mw.kwargs["expose_headers"]}
        sent = {"x-ratelimit-limit", "x-ratelimit-remaining", "retry-after",
                "x-request-id"}
        self.assertTrue(sent <= exposed, exposed)


if __name__ == "__main__":
    unittest.main()
