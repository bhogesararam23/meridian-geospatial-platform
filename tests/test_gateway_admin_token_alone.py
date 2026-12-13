#!/usr/bin/env python3
"""Admin routes authenticate with X-Admin-Token alone (#7).

Does not import tests.db_util. Auth stays on (default) so the regression
is the production path: admin token without an API key must not 401.
"""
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


class AdminTokenAloneTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from meridian.gateway import server as gw
        cls.gw = gw
        cls.client = TestClient(gw.app)

    def test_no_credentials_401(self):
        with patch.dict(os.environ, _ENV, clear=False):
            r = self.client.get("/v1/admin/keys")
            self.assertEqual(r.status_code, 401)
            self.assertEqual(r.json()["error"]["code"], "unauthorized")

    def test_wrong_token_403(self):
        with patch.dict(os.environ, _ENV, clear=False):
            r = self.client.get(
                "/v1/admin/keys",
                headers={"X-Admin-Token": "nope"},
            )
            self.assertEqual(r.status_code, 403)
            self.assertEqual(r.json()["error"]["code"], "forbidden")

    def test_admin_token_alone_skips_api_key(self):
        """Valid admin token must not require Authorization / hit verify_key."""
        conn = MagicMock()
        with patch.dict(os.environ, _ENV, clear=False), \
             patch.object(self.gw, "connect", return_value=conn) as p_connect, \
             patch.object(self.gw.auth, "verify_key",
                          side_effect=AssertionError("verify_key must not run")) as p_verify, \
             patch.object(self.gw.auth, "list_keys", return_value=[]):
            r = self.client.get(
                "/v1/admin/keys",
                headers={"X-Admin-Token": "op-secret"},
            )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json(), {"keys": []})
        p_verify.assert_not_called()
        p_connect.assert_called()  # handler still uses DB for the listing

    def test_api_key_without_admin_token_still_401(self):
        with patch.dict(os.environ, _ENV, clear=False):
            r = self.client.get(
                "/v1/admin/keys",
                headers={"Authorization": "Bearer mrk_d_not-a-real-key"},
            )
            self.assertEqual(r.status_code, 401)
            self.assertEqual(r.json()["error"]["code"], "unauthorized")


if __name__ == "__main__":
    unittest.main()
