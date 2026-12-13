#!/usr/bin/env python3
"""Admin routes stay gated when MERIDIAN_GATEWAY_AUTH=off (#5).

Does not import tests.db_util (no migrate-on-import, no PostGIS).
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

ADMIN_PATHS = (
    "/v1/admin/keys",
    "/v1/usage",
    "/v1/raster/cache",
)


class AdminAuthOffTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["MERIDIAN_GATEWAY_AUTH"] = "off"
        os.environ["MERIDIAN_ADMIN_TOKEN"] = "secret-admin"
        os.environ["MERIDIAN_GATEWAY_BIND"] = "0.0.0.0"
        from fastapi.testclient import TestClient
        from meridian.gateway import server as gw
        cls.gw = gw
        cls.client = TestClient(gw.app)

    def test_admin_paths_forbidden_without_token(self):
        for path in ADMIN_PATHS:
            r = self.client.get(path)
            self.assertEqual(r.status_code, 403, path)
            body = r.json()
            self.assertEqual(body["error"]["code"], "forbidden")

    def test_admin_paths_not_forbidden_with_token(self):
        headers = {"X-Admin-Token": "secret-admin"}
        for path in ADMIN_PATHS:
            r = self.client.get(path, headers=headers)
            self.assertNotEqual(r.status_code, 403, path)
            self.assertNotEqual(r.status_code, 401, path)

    def test_wrong_token_forbidden(self):
        r = self.client.get(
            "/v1/admin/keys",
            headers={"X-Admin-Token": "nope"},
        )
        self.assertEqual(r.status_code, 403)

    def test_unset_admin_token_disables_admin_routes(self):
        with patch.dict(os.environ, {"MERIDIAN_ADMIN_TOKEN": ""}, clear=False):
            r = self.client.get(
                "/v1/admin/keys",
                headers={"X-Admin-Token": "secret-admin"},
            )
            self.assertEqual(r.status_code, 403)

    def test_insecure_bind_warning_when_auth_off(self):
        msg = self.gw.insecure_auth_bind_warning("0.0.0.0")
        self.assertIsNotNone(msg)
        self.assertIn("loopback", msg)
        self.assertIsNone(self.gw.insecure_auth_bind_warning("127.0.0.1"))


if __name__ == "__main__":
    unittest.main()
