#!/usr/bin/env python3
"""Non-ASCII admin tokens and auth DB failures must not 500 (#6)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class AdminTokenBytesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("MERIDIAN_ADMIN_TOKEN", "secret-admin")
        os.environ.setdefault("MERIDIAN_GATEWAY_AUTH", "on")
        from fastapi.testclient import TestClient
        from meridian.gateway import server as gw
        cls.gw = gw
        cls.client = TestClient(gw.app)

    def setUp(self):
        self.gw.POOL.drain_idle()

    def test_latin1_header_does_not_raise(self):
        req = MagicMock()
        req.headers.get.return_value = "caf\xe9"
        with patch.dict(os.environ, {"MERIDIAN_ADMIN_TOKEN": "secret-admin"}):
            self.assertFalse(self.gw._admin_ok(req))

    def test_metrics_latin1_header_is_403(self):
        req = MagicMock()
        req.headers.get.return_value = "caf\xe9"
        with patch.dict(os.environ, {"MERIDIAN_ADMIN_TOKEN": "secret-admin"}):
            resp = self.gw.metrics(req)
        self.assertEqual(resp.status_code, 403)

    def test_oversized_admin_token_is_403(self):
        r = self.client.get(
            "/v1/admin/keys",
            headers={"X-Admin-Token": "a" * 8000},
        )
        self.assertEqual(r.status_code, 403)

    def test_db_outage_during_auth_is_503_envelope(self):
        with patch.dict(os.environ, {"MERIDIAN_GATEWAY_AUTH": "on"}, clear=False):
            with patch.object(self.gw, "connect", side_effect=RuntimeError("pg down")):
                r = self.client.get(
                    "/v1/system/health",
                    headers={"Authorization": "Bearer mrk_d_" + ("A" * 40)},
                )
        self.assertEqual(r.status_code, 503)
        body = r.json()
        self.assertEqual(body["error"]["code"], "upstream_unavailable")
        self.assertIn("request_id", body["error"])

    def test_utf8_capped_rejects_oversize(self):
        self.assertEqual(self.gw._utf8_capped("a" * 8000), b"")
        self.assertEqual(self.gw._utf8_capped("ok"), b"ok")


if __name__ == "__main__":
    unittest.main()
