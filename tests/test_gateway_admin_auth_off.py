#!/usr/bin/env python3
"""Admin routes stay gated when MERIDIAN_GATEWAY_AUTH=off (#5).

Does not import tests.db_util (no migrate-on-import, no PostGIS).
Env is patched per test so other gateway tests keep API-key auth on.
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

ADMIN_PATHS = (
    "/v1/admin/keys",
    "/v1/usage",
    "/v1/raster/cache",
)

_AUTH_OFF = {
    "MERIDIAN_GATEWAY_AUTH": "off",
    "MERIDIAN_ADMIN_TOKEN": "secret-admin",
    "MERIDIAN_GATEWAY_BIND": "0.0.0.0",  # noqa: S104 — deliberately non-loopback to exercise the warning path
}


class AdminAuthOffTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from meridian.gateway import server as gw
        cls.gw = gw
        cls.client = TestClient(gw.app)

    def test_admin_paths_unauthorized_without_token(self):
        with patch.dict(os.environ, _AUTH_OFF, clear=False):
            for path in ADMIN_PATHS:
                r = self.client.get(path)
                self.assertEqual(r.status_code, 401, path)
                body = r.json()
                self.assertEqual(body["error"]["code"], "unauthorized")

    def test_admin_paths_not_forbidden_with_token(self):
        conn = MagicMock()
        with patch.dict(os.environ, _AUTH_OFF, clear=False), \
             patch.object(self.gw, "connect", return_value=conn), \
             patch.object(self.gw.auth, "list_keys", return_value=[]), \
             patch.object(self.gw.ratelimit, "usage_summary",
                          return_value={"events": 0}):
            headers = {"X-Admin-Token": "secret-admin"}
            for path in ADMIN_PATHS:
                r = self.client.get(path, headers=headers)
                self.assertNotEqual(r.status_code, 403, path)
                self.assertNotEqual(r.status_code, 401, path)

    def test_wrong_token_forbidden(self):
        with patch.dict(os.environ, _AUTH_OFF, clear=False):
            r = self.client.get(
                "/v1/admin/keys",
                headers={"X-Admin-Token": "nope"},
            )
            self.assertEqual(r.status_code, 403)

    def test_unset_admin_token_disables_admin_routes(self):
        env = {**_AUTH_OFF, "MERIDIAN_ADMIN_TOKEN": ""}
        with patch.dict(os.environ, env, clear=False):
            r = self.client.get(
                "/v1/admin/keys",
                headers={"X-Admin-Token": "secret-admin"},
            )
            self.assertEqual(r.status_code, 403)

    def test_insecure_bind_warning_when_auth_off(self):
        with patch.dict(os.environ, _AUTH_OFF, clear=False):
            msg = self.gw.insecure_auth_bind_warning("0.0.0.0")  # noqa: S104 — deliberately non-loopback to exercise the warning path
            self.assertIsNotNone(msg)
            self.assertIn("loopback", msg)
            self.assertIsNone(self.gw.insecure_auth_bind_warning("127.0.0.1"))


if __name__ == "__main__":
    unittest.main()
