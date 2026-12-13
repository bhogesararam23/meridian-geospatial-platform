#!/usr/bin/env python3
"""Client X-Request-Id is validated before echo (#13)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_ENV = {
    "MERIDIAN_GATEWAY_AUTH": "off",
    "MERIDIAN_ADMIN_TOKEN": "secret-admin",
}


class RequestIdValidationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from meridian.gateway import server as gw
        cls.gw = gw
        cls.client = TestClient(gw.app)

    def test_valid_request_id_echoed(self):
        with patch.dict(os.environ, _ENV, clear=False):
            r = self.client.get(
                "/health",
                headers={"X-Request-Id": "abc_DEF.9-z"},
            )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("x-request-id"), "abc_DEF.9-z")

    def test_oversize_is_replaced(self):
        with patch.dict(os.environ, _ENV, clear=False):
            r = self.client.get(
                "/health",
                headers={"X-Request-Id": "a" * 65},
            )
        rid = r.headers.get("x-request-id") or ""
        self.assertNotEqual(rid, "a" * 65)
        self.assertLessEqual(len(rid), 64)
        self.assertRegex(rid, r"^[A-Za-z0-9._-]+$")

    def test_control_characters_replaced(self):
        with patch.dict(os.environ, _ENV, clear=False):
            r = self.client.get(
                "/health",
                headers={"X-Request-Id": "x\tinjected"},
            )
        rid = r.headers.get("x-request-id") or ""
        self.assertNotIn("\t", rid)
        self.assertNotEqual(rid, "x\tinjected")

    def test_empty_generates_fresh(self):
        with patch.dict(os.environ, _ENV, clear=False):
            r = self.client.get("/health", headers={"X-Request-Id": ""})
        rid = r.headers.get("x-request-id") or ""
        self.assertTrue(rid)
        self.assertRegex(rid, r"^[A-Za-z0-9._-]{1,64}$")

    def test_sanitize_helper_rejects_bad(self):
        self.assertEqual(
            self.gw._sanitize_request_id("ok.id_1-2"), "ok.id_1-2")
        bad = self.gw._sanitize_request_id("not ok")
        self.assertNotEqual(bad, "not ok")
        self.assertRegex(bad, r"^[A-Za-z0-9._-]{1,64}$")


if __name__ == "__main__":
    unittest.main()
