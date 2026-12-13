#!/usr/bin/env python3
"""Gateway-owned errors use {error:{code,message,request_id}} (#9)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_AUTH_OFF = {"MERIDIAN_GATEWAY_AUTH": "off"}


class ErrorEnvelopeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from meridian.gateway import server as gw
        cls.gw = gw
        cls.client = TestClient(gw.app)

    def _assert_envelope(self, r, status, code):
        self.assertEqual(r.status_code, status, r.text)
        body = r.json()
        self.assertNotIn("detail", body)
        err = body["error"]
        self.assertEqual(err["code"], code)
        self.assertIn("message", err)
        self.assertTrue(err.get("request_id"))
        self.assertEqual(r.headers.get("x-request-id"), err["request_id"])

    def test_unknown_route_404_envelope(self):
        with patch.dict(os.environ, _AUTH_OFF, clear=False):
            r = self.client.get("/v1/does-not-exist")
        self._assert_envelope(r, 404, "not_found")

    def test_validation_422_envelope(self):
        with patch.dict(os.environ, _AUTH_OFF, clear=False):
            r = self.client.get("/v1/data/coverage/grid",
                                params={"zoom": "not-an-int"})
        self._assert_envelope(r, 422, "validation_error")

    def test_catalogue_404_unwraps_detail(self):
        conn = MagicMock()
        exc = HTTPException(404, {"error": {
            "code": "not_found", "message": "release not found"}})
        with patch.dict(os.environ, _AUTH_OFF, clear=False), \
             patch.object(self.gw, "connect", return_value=conn), \
             patch.object(self.gw.catalogue, "get_release", side_effect=exc):
            r = self.client.get("/v1/data/releases/nope")
        self._assert_envelope(r, 404, "not_found")
        self.assertEqual(r.json()["error"]["message"], "release not found")


if __name__ == "__main__":
    unittest.main()
